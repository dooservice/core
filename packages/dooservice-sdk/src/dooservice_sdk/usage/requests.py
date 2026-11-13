"""What each instance served over the last hour, read from the proxy's access log.

Traefik writes one JSON line per request to its own log. Each heartbeat reads the lines
since the last one and adds them to the hour's count per instance: requests, how many the
server failed, and how long they took, in buckets, so the hour's 95th percentile costs no
memory. A router is matched to the instance whose name it starts with, the longest one,
since an instance's routers are its name with a suffix.
"""

from __future__ import annotations

from collections import deque
import json
import time
from typing import TYPE_CHECKING

import msgspec

from .constants import (
    LATENCY_BOUNDS_MS,
    LATENCY_PERCENTILE,
    LONG_LIVED_SUFFIXES,
    NANOSECONDS_PER_MS,
    REQUESTS_WINDOW_SECONDS,
    SERVER_ERROR_FROM,
    SHARED_CONTAINERS,
)

if TYPE_CHECKING:
    from dooservice_docker import DockerClient


class ServedRequests(msgspec.Struct, frozen=True):
    requests: int = 0
    server_errors: int = 0
    #: Milliseconds; 0 with no request to measure.
    p95_ms: int = 0


class Tally:
    def __init__(self) -> None:
        self.requests = 0
        self.server_errors = 0
        self.buckets = [0] * (len(LATENCY_BOUNDS_MS) + 1)

    def add(self, status: int, duration_ms: float | None) -> None:
        self.requests += 1
        if status >= SERVER_ERROR_FROM:
            self.server_errors += 1
        if duration_ms is not None:
            index = next(
                (i for i, bound in enumerate(LATENCY_BOUNDS_MS) if duration_ms <= bound), len(LATENCY_BOUNDS_MS)
            )
            self.buckets[index] += 1


class RequestLog:
    def __init__(self, docker: DockerClient) -> None:
        self.docker = docker
        self.read_until: int | None = None
        self.rounds: deque[tuple[float, dict[str, Tally]]] = deque()

    async def read(self, names: list[str]) -> None:
        """The lines since the last read, counted for these instances. The first read only
        starts the clock: what was served before the agent came up is not counted."""
        now = int(time.time())
        since, self.read_until = self.read_until, now
        if since is None or since >= now:
            return
        text = await self.docker.logs_since(SHARED_CONTAINERS["traefik"], since, now)
        self.rounds.append((time.monotonic(), self.tally(text, sorted(names, key=len, reverse=True))))
        cutoff = time.monotonic() - REQUESTS_WINDOW_SECONDS
        while self.rounds and self.rounds[0][0] < cutoff:
            self.rounds.popleft()

    def tally(self, text: str, names: list[str]) -> dict[str, Tally]:
        counted: dict[str, Tally] = {}
        for line in text.splitlines():
            if not line.startswith("{"):
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            router = str(entry.get("RouterName", "")).split("@", 1)[0]
            name = self.owner(router, names)
            if name is None:
                continue
            status = int(entry.get("DownstreamStatus") or 0)
            long_lived = router.endswith(LONG_LIVED_SUFFIXES)
            duration = None if long_lived else float(entry.get("Duration") or 0) / NANOSECONDS_PER_MS
            counted.setdefault(name, Tally()).add(status, duration)
        return counted

    @staticmethod
    def owner(router: str, names: list[str]) -> str | None:
        """`names` longest first, so `ventas-dev` is not taken for `ventas`."""
        for name in names:
            if router == name or router.startswith(f"{name}-"):
                return name
        return None

    def of(self, name: str) -> ServedRequests:
        total = Tally()
        for _, counted in self.rounds:
            tally = counted.get(name)
            if tally is None:
                continue
            total.requests += tally.requests
            total.server_errors += tally.server_errors
            total.buckets = [a + b for a, b in zip(total.buckets, tally.buckets, strict=True)]
        return ServedRequests(total.requests, total.server_errors, self.percentile(total.buckets))

    @staticmethod
    def percentile(buckets: list[int]) -> int:
        """The upper end of the bucket the percentile falls in; past the last bound, the last bound."""
        timed = sum(buckets)
        if timed == 0:
            return 0
        wanted = timed * LATENCY_PERCENTILE
        seen = 0
        for index, count in enumerate(buckets):
            seen += count
            if seen >= wanted:
                return LATENCY_BOUNDS_MS[min(index, len(LATENCY_BOUNDS_MS) - 1)]
        return LATENCY_BOUNDS_MS[-1]
