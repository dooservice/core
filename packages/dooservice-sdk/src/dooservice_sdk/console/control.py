"""What an operator container asks of the agent, and nothing more.

The operator has no Docker socket, no git credentials and no way to name another
environment. It has one unix socket, created for its session in a directory mounted into
it alone, and every request on it acts on the environment the session was opened for:
which socket it is decides which environment, so there is no identifier to forge.

One JSON request per connection, then JSON lines until one says `eof`:

    → {"action": "restart", "args": {}}
    ← {"rc": 0, "eof": false, "payload": "Restarting odoo…"}
    ← {"rc": 0, "eof": true, "payload": ""}

`publish` pushes what was committed and opens its pull requests, and only for a session
opened by somebody who may publish: otherwise there is nothing to publish with.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import contextlib
from enum import StrEnum
import logging
import os
from pathlib import Path

import msgspec

from dooservice_docker import DockerClient
from dooservice_models.constants import OPERATOR_GID, OPERATOR_LOGS_DEFAULT_LINES

from ..code import PublishResult, TestRun
from ..errors import CoreError, PublishIncompleteError, PublishNeedsTokenError
from .constants import MAX_LOG_LINES, RECORDED_CHARACTERS, REQUEST_LIMIT_BYTES
from .holds import EnvironmentHolds
from .sidecar import OperatorWorkspace

log = logging.getLogger(__name__)


class ControlAction(StrEnum):
    STATUS = "status"
    RESTART = "restart"
    LOGS = "logs"
    AI_BEGIN = "ai_begin"
    AI_END = "ai_end"
    PUBLISH = "publish"
    RECORD = "record"


class ExitCode:
    OK = 0
    FAILED = 1
    USAGE = 64


class ControlRequest(msgspec.Struct):
    action: str
    args: dict = msgspec.field(default_factory=dict)


class PublishRequest(msgspec.Struct):
    """`dooservice publish`: the pull request's title and description, whether it opens as a
    draft, and the session's test runs."""

    title: str = ""
    body: str = ""
    draft: bool = False
    tests: list[TestRun] = msgspec.field(default_factory=list)


Publish = Callable[[PublishRequest], Awaitable[PublishResult]]


class RecordRequest(msgspec.Struct):
    text: str = ""


Record = Callable[[str], Awaitable[None]]


class LogsRequest(msgspec.Struct):
    lines: int = OPERATOR_LOGS_DEFAULT_LINES
    follow: bool = False


class ControlServer:
    SOCKET_MODE = 0o660

    def __init__(
        self,
        socket_path: Path,
        session_id: str,
        workspace: OperatorWorkspace,
        docker: DockerClient,
        holds: EnvironmentHolds,
        publish: Publish | None = None,
        record: Record | None = None,
    ) -> None:
        self.socket_path = socket_path
        self.session_id = session_id
        self.workspace = workspace
        self.docker = docker
        self.holds = holds
        self.publish = publish
        self.record = record
        self.server: asyncio.Server | None = None
        self.connections: set[asyncio.Task] = set()

    async def start(self) -> None:
        """The socket, readable by the operator's group and by nobody else on the host."""
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        self.socket_path.parent.chmod(0o755)
        self.socket_path.unlink(missing_ok=True)
        self.server = await asyncio.start_unix_server(
            self.accept,
            path=str(self.socket_path),
            limit=REQUEST_LIMIT_BYTES,
        )
        if os.geteuid() == 0:
            os.chown(self.socket_path, 0, OPERATOR_GID)
        self.socket_path.chmod(self.SOCKET_MODE)

    async def stop(self) -> None:
        if self.server is not None:
            self.server.close()
        for connection in list(self.connections):
            connection.cancel()
        if self.connections:
            await asyncio.gather(*self.connections, return_exceptions=True)
        if self.server is not None:
            await self.server.wait_closed()
            self.server = None
        self.socket_path.unlink(missing_ok=True)

    async def accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        assert task is not None, "asyncio runs each connection in its own task"
        self.connections.add(task)
        try:
            await self.serve(reader, writer)
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            self.connections.discard(task)
            writer.close()

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = await reader.readline()
            request = msgspec.json.decode(line, type=ControlRequest)
            action = ControlAction(request.action)
        except (ValueError, msgspec.DecodeError, asyncio.LimitOverrunError):
            await self.answer(writer, ExitCode.USAGE, "not a request this platform understands", eof=True)
            return

        try:
            async with contextlib.aclosing(self.perform(action, request.args)) as payloads:
                async for payload in payloads:
                    await self.answer(writer, ExitCode.OK, payload)
        except (msgspec.ValidationError, ValueError) as error:
            await self.answer(writer, ExitCode.USAGE, f"bad arguments: {error}", eof=True)
            return
        except CoreError as error:
            await self.answer(writer, ExitCode.FAILED, str(error), eof=True)
            return
        except Exception:
            log.exception("Console %s: %s failed", self.session_id, action)
            await self.answer(writer, ExitCode.FAILED, f"{action} failed on the platform", eof=True)
            return
        await self.answer(writer, ExitCode.OK, "", eof=True)

    async def answer(self, writer: asyncio.StreamWriter, code: int, payload: str, eof: bool = False) -> None:
        writer.write(msgspec.json.encode({"rc": code, "eof": eof, "payload": payload}) + b"\n")
        await writer.drain()

    async def perform(self, action: ControlAction, args: dict):
        match action:
            case ControlAction.STATUS:
                yield await self.status()
            case ControlAction.RESTART:
                yield f"Restarting {self.workspace.environment_name}…"
                await self.docker.restart_container(self.workspace.environment_container)
                yield "Restarted. Give Odoo a few seconds to come back up."
            case ControlAction.LOGS:
                request = msgspec.convert(args, LogsRequest)
                stream = await self.docker.open_log_stream(
                    self.workspace.environment_container,
                    max(1, min(request.lines, MAX_LOG_LINES)),
                    request.follow,
                )
                try:
                    async for line in stream.lines():
                        yield line
                finally:
                    await stream.close()
            case ControlAction.AI_BEGIN:
                self.holds.claim_ai(self.workspace.environment_id, self.session_id)
            case ControlAction.AI_END:
                self.holds.release_ai(self.workspace.environment_id, self.session_id)
            case ControlAction.RECORD:
                if self.record is not None:
                    request = msgspec.convert(args, RecordRequest)
                    await self.record(request.text[:RECORDED_CHARACTERS])
            case ControlAction.PUBLISH:
                if self.publish is None:
                    raise PublishNeedsTokenError()
                request = msgspec.convert(args, PublishRequest)
                yield "Publishing what was committed…"
                published = await self.publish(request)
                for line in published.lines():
                    yield line
                if published.failed:
                    raise PublishIncompleteError(len(published.failed))

    async def status(self) -> str:
        info = await self.docker.inspect_container(self.workspace.environment_container)
        workspace = self.workspace
        return f"{workspace.environment_name}: {info.state} · Odoo {workspace.odoo_version} · {workspace.build_url}"
