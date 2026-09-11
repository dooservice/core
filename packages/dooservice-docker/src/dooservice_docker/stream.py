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

from .errors import ExecStartFailedError

HEADER_END = b"\r\n\r\n"


class ExecStream:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader = reader
        self.writer = writer

    @classmethod
    async def start(cls, socket_path: str, api_version: str, exec_id: str) -> ExecStream:
        reader, writer = await asyncio.open_unix_connection(socket_path)
        body = json.dumps({"Detach": False, "Tty": True}).encode()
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
