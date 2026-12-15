"""Calling gitd: the Connect protocol, in JSON, over the Unix socket it answers on.

The protocol is plain HTTP — a call is a POST, a stream is a POST whose answer is a
sequence of framed messages — so `httpx`, which the agent already carries and which
speaks to a Unix socket natively, is all it takes. No gRPC stack in the agent's binary,
and no protobuf: the messages are the structs in `requests` and `answers`.

What went wrong comes back as metadata gitd adds to every error, so nothing here has to
decode a protobuf detail to know whether a credential was refused.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TypeVar

import httpx
import msgspec

from ..errors import GitdFailure, GitdUnavailableError
from .answers import Event, InfoResponse, Progress
from .frames import Frames
from .requests import InfoRequest, Message

Answer = TypeVar("Answer")
Report = Callable[[Progress], Awaitable[None]]


class GitdClient:
    def __init__(self, socket: Path, timeout: float = 1800.0) -> None:
        self.socket = socket
        self.timeout = timeout

    def connection(self, timeout: float) -> httpx.AsyncClient:
        transport = httpx.AsyncHTTPTransport(uds=str(self.socket))
        return httpx.AsyncClient(transport=transport, base_url="http://gitd", timeout=timeout)

    async def call(self, procedure: str, request: Message, answer: type[Answer], timeout: float = 0) -> Answer:
        """One unary call, such as `RepositoryService/Probe`."""
        headers = {"Content-Type": "application/json", "Connect-Protocol-Version": "1"}
        async with self.connection(timeout or self.timeout) as client:
            try:
                response = await client.post(
                    f"/gitd.v1.{procedure}", content=msgspec.json.encode(request), headers=headers
                )
            except httpx.TransportError as error:
                raise GitdUnavailableError(str(self.socket), str(error)) from error
        if response.status_code != httpx.codes.OK:
            raise GitdRefusal.refused(response.headers, msgspec.json.decode(response.content))
        return msgspec.json.decode(response.content, type=answer, strict=False)

    async def info(self) -> InfoResponse | None:
        """What gitd says about itself, or nothing when it does not answer."""
        try:
            return await self.call("ServerService/Info", InfoRequest(), InfoResponse, timeout=3)
        except (GitdFailure, GitdUnavailableError):
            return None

    async def stream(
        self, procedure: str, request: Message, result: type[Answer], report: Report | None = None
    ) -> Answer:
        """One server-streaming call: its progress is reported, and its result returned."""
        headers = {"Content-Type": "application/connect+json", "Connect-Protocol-Version": "1"}
        body = Frames.framed(msgspec.json.encode(request))
        async with self.connection(self.timeout) as client:
            try:
                async with client.stream("POST", f"/gitd.v1.{procedure}", content=body, headers=headers) as response:
                    if response.status_code != httpx.codes.OK:
                        raise GitdRefusal.refused(response.headers, msgspec.json.decode(await response.aread()))
                    return await self.read(Frames.frames(response.aiter_bytes()), result, report)
            except httpx.TransportError as error:
                raise GitdUnavailableError(str(self.socket), str(error)) from error

    @staticmethod
    async def read(messages, result: type[Answer], report: Report | None) -> Answer:
        final: Answer | None = None
        async for ends, message in messages:
            if ends:
                ending = msgspec.json.decode(message)
                if ending.get("error"):
                    raise GitdRefusal.refused(ending.get("metadata", {}), ending["error"])
                continue
            event = msgspec.json.decode(message, type=Event[result], strict=False)
            if event.progress is not None and report is not None:
                await report(event.progress)
            if event.result is not None:
                final = event.result
        if final is None:
            raise GitdFailure("REASON_GIT_FAILED", "gitd ended the stream without a result")
        return final


class GitdRefusal:
    """What gitd says when it refuses."""

    @staticmethod
    def refused(metadata, error: dict) -> GitdFailure:
        """The failure an error names, read from the metadata gitd adds to it."""

        def first(name: str) -> str:
            value = metadata.get(name) or metadata.get(name.lower()) or ""
            return value[0] if isinstance(value, list) and value else str(value)

        said = first("Gitd-Said") or str(error.get("message", ""))
        keys = tuple(key for key in first("Gitd-Keys").split(",") if key)
        return GitdFailure(first("Gitd-Reason") or "REASON_GIT_FAILED", said, first("Gitd-Repository"), keys)
