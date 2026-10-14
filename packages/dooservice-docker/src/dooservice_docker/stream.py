"""A running process's terminal, as an async pair of byte streams.

docker-py can hand back the socket of a started exec, but only by reaching into its
HTTP response, and bytes the process writes before that hand-off can sit in the
response's own buffer where nothing reads them — the first prompt of a shell, gone.
Starting the exec here instead, with the connection upgrade the Docker API documents,
keeps every byte in one reader and never ties up a thread for the life of a session.

It also makes backpressure free. A session that stops reading stops the kernel buffer
from draining, which stops the process from writing: a runaway `cat` slows down at its
source instead of piling up somewhere between here and a browser.
"""

from __future__ import annotations

import asyncio
import contextlib
import json

from .constants import HEADER_END
from .errors import ExecStartFailedError


class ExecStream:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader = reader
        self.writer = writer

    @classmethod
    async def start(cls, socket_path: str, api_version: str, exec_id: str, tty: bool = True) -> ExecStream:
        """Open the process and keep both ends of it.

        `tty` has to say the same thing it said when the process was created: Docker
        decides how to hand the output over from this flag, and a stream that was framed
        because the process has no terminal, opened as if it had one, delivers nothing.
        """
        reader, writer = await asyncio.open_unix_connection(socket_path)
        body = json.dumps({"Detach": False, "Tty": tty}).encode()
        request = (
            f"POST /v{api_version}/exec/{exec_id}/start HTTP/1.1\r\n"
            "Host: docker\r\n"
            "Content-Type: application/json\r\n"
            "Connection: Upgrade\r\n"
            "Upgrade: tcp\r\n"
            f"Content-Length: {len(body)}\r\n\r\n"
        ).encode() + body
        writer.write(request)
        await writer.drain()

        head = await reader.readuntil(HEADER_END)
        status = head.split(b"\r\n", 1)[0].decode(errors="replace")
        if " 101 " not in status and " 200 " not in status:
            writer.close()
            raise ExecStartFailedError(exec_id, status)
        return cls(reader, writer)

    async def read(self, limit: int) -> bytes:
        """Up to `limit` bytes of output, or nothing once the process has exited."""
        return await self.reader.read(limit)

    async def write(self, data: bytes) -> None:
        self.writer.write(data)
        await self.writer.drain()

    async def close(self) -> None:
        self.writer.close()
        with contextlib.suppress(OSError, ConnectionError):
            await self.writer.wait_closed()


class LogStream:
    """A container's log, read as it is written.

    Asked for over HTTP/1.0 so the daemon sends the body as it comes and closes when it
    is done, with no chunked encoding to undo. A container without a terminal — every
    Odoo container — sends its log multiplexed: each frame starts with eight bytes
    saying which stream it is and how long it runs.
    """

    FRAME_HEADER_BYTES = 8

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader = reader
        self.writer = writer

    @classmethod
    async def open(
        cls,
        socket_path: str,
        api_version: str,
        container_id: str,
        tail: int,
        follow: bool,
    ) -> LogStream:
        reader, writer = await asyncio.open_unix_connection(socket_path)
        query = f"stdout=1&stderr=1&tail={tail}&follow={1 if follow else 0}"
        path = f"/v{api_version}/containers/{container_id}/logs?{query}"
        writer.write(f"GET {path} HTTP/1.0\r\nHost: docker\r\n\r\n".encode())
        await writer.drain()
        head = await reader.readuntil(HEADER_END)
        status = head.split(b"\r\n", 1)[0].decode(errors="replace")
        if " 200 " not in status:
            writer.close()
            raise ExecStartFailedError(container_id, status)
        return cls(reader, writer)

    async def lines(self):
        """Each line of the log, decoded, until the container stops writing or the stream ends."""
        pending = b""
        while True:
            try:
                header = await self.reader.readexactly(self.FRAME_HEADER_BYTES)
            except asyncio.IncompleteReadError:
                break
            size = int.from_bytes(header[4:], "big")
            pending += await self.reader.readexactly(size)
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                yield line.decode("utf-8", errors="replace")
        if pending:
            yield pending.decode("utf-8", errors="replace")

    async def close(self) -> None:
        self.writer.close()
        with contextlib.suppress(OSError, ConnectionError):
            await self.writer.wait_closed()
