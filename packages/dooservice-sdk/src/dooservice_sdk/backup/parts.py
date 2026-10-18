"""Sending the parts of one file to a multipart upload, a few at a time.

Each part is read from its own offset when its turn comes, so only the parts in flight
are in memory. A part is sealed on its own when the destination wants it sealed, which
is what lets them go in any order.
"""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

import httpx

from .constants import PART_ATTEMPTS, PARTS_IN_FLIGHT
from .failure import Failure
from .sealing import PartSealer

log = logging.getLogger(__name__)


class PartUpload:
    def __init__(self, path: Path, plan: dict, client: httpx.AsyncClient) -> None:
        self.path = path
        self.plan = plan
        self.client = client
        self.part_size = plan["part_size"]
        urls = plan["part_urls"]
        self.sealer = PartSealer(plan["seal_key"], self.part_size, len(urls)) if plan.get("seal_key") else None
        self.gate = asyncio.Semaphore(PARTS_IN_FLIGHT)

    async def sent(self) -> tuple[list[dict], int]:
        """Every part, as the bucket wants them listed to finish, and the bytes sent. The
        first part that fails for good stops the ones still going."""
        async with asyncio.TaskGroup() as group:
            tasks = [
                group.create_task(self.part(number, url)) for number, url in enumerate(self.plan["part_urls"], start=1)
            ]
        done = [task.result() for task in tasks]
        parts = [entry for entry, _ in done if entry]
        return parts, sum(size for _, size in done)

    def read(self, number: int) -> bytes:
        with self.path.open("rb") as handle:
            return os.pread(handle.fileno(), self.part_size, (number - 1) * self.part_size)

    async def part(self, number: int, url: str) -> tuple[dict, int]:
        async with self.gate:
            chunk = await asyncio.to_thread(self.read, number)
            if not chunk:
                return {}, 0
            body = self.sealer.part(number, chunk) if self.sealer else chunk
            return {"PartNumber": number, "ETag": await self.put(url, body)}, len(body)

    async def put(self, url: str, body: bytes) -> str:
        """Send one part, trying again after a pause that grows, and return its ETag.

        A part URL is signed for twelve hours, so waiting costs nothing but time; giving
        up costs the whole upload.
        """
        for attempt in range(1, PART_ATTEMPTS):
            try:
                return await self.once(url, body)
            except (httpx.TransportError, httpx.HTTPStatusError) as error:
                log.warning("Part upload failed (attempt %d of %d): %s", attempt, PART_ATTEMPTS, Failure(error))
                await asyncio.sleep(2**attempt)
        return await self.once(url, body)

    async def once(self, url: str, body: bytes) -> str:
        response = await self.client.put(url, content=body)
        response.raise_for_status()
        return response.headers["ETag"]
