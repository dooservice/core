"""One terminal, bridged between a process's PTY and a browser over NATS.

Output is numbered by byte offset and the browser acknowledges how far it has drawn.
Once too much is unacknowledged the session stops reading the process, and the process
blocks on its next write: a runaway command slows down at its source instead of being
cut off in the middle of an escape sequence by a server that decided the browser was
too slow to keep.

The last stretch of output is kept, so a browser that reconnects — a dropped socket, a
reloaded page — asks to resume from what it last drew and gets the rest, instead of an
empty screen over a shell that is still there.
"""

from __future__ import annotations

import asyncio
import logging
import time

from dooservice_transport import subjects
import msgspec
from nats.aio.client import Client as NatsClient
from nats.aio.msg import Msg
from nats.aio.subscription import Subscription

from dooservice_docker import DockerClient, ExecStream
from dooservice_models.constants import (
    CONSOLE_IDLE_TIMEOUT_SECONDS,
    CONSOLE_MAX_SECONDS,
    CONSOLE_OFFSET_HEADER_BYTES,
    CONSOLE_PING_TIMEOUT_SECONDS,
    CONSOLE_READ_CHUNK_BYTES,
    CONSOLE_REPLAY_BYTES,
    CONSOLE_TERMINAL_ENVIRONMENT,
    CONSOLE_UNACKED_WINDOW_BYTES,
    CONSOLE_WATCHDOG_INTERVAL_SECONDS,
)
from dooservice_protocol import ConsoleControl, ConsoleControlType, ConsoleEvent, ConsoleEventType, ConsoleTool

log = logging.getLogger(__name__)


class EndReason:
    CLOSED    = "closed"
    EXITED    = "exited"
    ABANDONED = "abandoned"
    IDLE      = "idle"
    EXPIRED   = "expired"
    FAILED    = "failed"
    STOPPED   = "agent_stopped"


class ConsoleSession:
    def __init__(
        self,
        session_id:   str,
        agent_id:     str,
        nc:           NatsClient,
        docker:       DockerClient,
        container_id: str,
        tool:         ConsoleTool,
        cols:         int,
        rows:         int,
    ) -> None:
        self.session_id   = session_id
        self.agent_id     = agent_id
        self.nc           = nc
        self.docker       = docker
        self.container_id = container_id
        self.tool         = tool
        self.cols         = cols
        self.rows         = rows

        self.exec_id: str | None         = None
        self.stream: ExecStream | None   = None
        self.subscriptions: list[Subscription] = []

        self.replay        = bytearray()
        self.replay_start  = 0
        self.sent          = 0
        self.acked         = 0
        self.window_open   = asyncio.Event()
        self.window_open.set()

        now = time.monotonic()
        self.started_at    = now
        self.last_ping     = now
        self.last_activity = now
        self.finished      = asyncio.Event()
        self.end_reason    = ""

    @property
    def pid_file(self) -> str:
        return f"/tmp/dooservice-console-{self.session_id}.pid"

    def command(self) -> list[str]:
        """The shell, started so that it can be found again to be stopped.

        Docker has no call that ends an exec, and closing the connection does not end
        the process: a shell left behind by every closed tab would pile up inside the
        environment's container. It records its own pid on the way in, which becomes
        the process group the session hangs up on its way out.
        """
        match self.tool:
            case ConsoleTool.ODOO:
                return [
                    "sh", "-c",
                    f"echo $$ > {self.pid_file}; command -v bash >/dev/null && exec bash -l; exec sh -l",
                ]

    async def listen(self) -> None:
        """Subscribe before anything is announced, so no early keystroke is dropped."""
        self.subscriptions = [
            await self.nc.subscribe(subjects.console_in(self.agent_id, self.session_id), cb=self.on_input),
            await self.nc.subscribe(subjects.console_ctl(self.agent_id, self.session_id), cb=self.on_control),
        ]

    async def run(self) -> None:
        try:
            self.exec_id = await self.docker.create_exec(
                self.container_id, self.command(), CONSOLE_TERMINAL_ENVIRONMENT,
            )
            self.stream  = await self.docker.open_exec_stream(self.exec_id)
            await self.docker.resize_exec(self.exec_id, self.cols, self.rows)
        except Exception as error:
            log.exception("Console %s could not start", self.session_id)
            await self.publish_event(ConsoleEvent(type=ConsoleEventType.ERROR, message=str(error)))
            self.finish(EndReason.FAILED)
            await self.tear_down()
            return

        await self.publish_ready()
        pump     = asyncio.create_task(self.pump_output())
        watchdog = asyncio.create_task(self.watch())
        await self.finished.wait()
        pump.cancel()
        watchdog.cancel()
        await asyncio.gather(pump, watchdog, return_exceptions=True)
        await self.tear_down()

    def finish(self, reason: str) -> None:
        """The first reason to end is the one recorded."""
        if not self.end_reason:
            self.end_reason = reason
        self.finished.set()

    async def pump_output(self) -> None:
        assert self.stream is not None
        while True:
            await self.window_open.wait()
            chunk = await self.stream.read(CONSOLE_READ_CHUNK_BYTES)
            if not chunk:
                self.finish(EndReason.EXITED)
                return
            self.last_activity = time.monotonic()
            offset = self.sent
            self.sent += len(chunk)
            self.remember(chunk)
            await self.publish_output(offset, bytes(chunk))
            if self.sent - self.acked > CONSOLE_UNACKED_WINDOW_BYTES:
                self.window_open.clear()

    def remember(self, chunk: bytes) -> None:
        self.replay.extend(chunk)
        overflow = len(self.replay) - CONSOLE_REPLAY_BYTES
        if overflow > 0:
            del self.replay[:overflow]
            self.replay_start += overflow

    async def watch(self) -> None:
        while True:
            await asyncio.sleep(CONSOLE_WATCHDOG_INTERVAL_SECONDS)
            now = time.monotonic()
            if now - self.last_ping > CONSOLE_PING_TIMEOUT_SECONDS:
                self.finish(EndReason.ABANDONED)
            elif now - self.last_activity > CONSOLE_IDLE_TIMEOUT_SECONDS:
                self.finish(EndReason.IDLE)
            elif now - self.started_at > CONSOLE_MAX_SECONDS:
                self.finish(EndReason.EXPIRED)

    async def on_input(self, message: Msg) -> None:
        if self.stream is None or self.finished.is_set():
            return
        now = time.monotonic()
        self.last_ping = now
        self.last_activity = now
        try:
            await self.stream.write(message.data)
        except (OSError, ConnectionError):
            self.finish(EndReason.EXITED)

    async def on_control(self, message: Msg) -> None:
        try:
            control = msgspec.json.decode(message.data, type=ConsoleControl)
        except msgspec.ValidationError:
            return
        self.last_ping = time.monotonic()
        match control.type:
            case ConsoleControlType.PING:
                return
            case ConsoleControlType.ACK:
                self.acknowledge(control.offset)
            case ConsoleControlType.RESUME:
                await self.resume(control.offset)
            case ConsoleControlType.RESIZE:
                await self.resize(control.cols, control.rows)
            case ConsoleControlType.CLOSE:
                self.finish(EndReason.CLOSED)

    def acknowledge(self, offset: int) -> None:
        self.acked = max(self.acked, min(offset, self.sent))
        if self.sent - self.acked <= CONSOLE_UNACKED_WINDOW_BYTES:
            self.window_open.set()

    async def resume(self, offset: int) -> None:
        """Replay what the browser has not drawn, and tell it where things stand.

        An offset older than what is kept cannot be honoured byte for byte: the browser
        is told to clear its screen, and gets everything still held.
        """
        if self.stream is not None:
            await self.publish_ready()
        start = offset
        if offset < self.replay_start or offset > self.sent:
            start = self.replay_start
            await self.publish_event(ConsoleEvent(type=ConsoleEventType.RESET, offset=start))
        position = start
        while position < self.sent:
            begin = position - self.replay_start
            chunk = bytes(self.replay[begin:begin + CONSOLE_READ_CHUNK_BYTES])
            await self.publish_output(position, chunk)
            position += len(chunk)
        self.acknowledge(start)

    async def resize(self, cols: int, rows: int) -> None:
        if cols <= 0 or rows <= 0:
            return
        self.cols, self.rows = cols, rows
        if self.exec_id is not None and not self.finished.is_set():
            await self.docker.resize_exec(self.exec_id, cols, rows)

    async def publish_output(self, offset: int, chunk: bytes) -> None:
        header = offset.to_bytes(CONSOLE_OFFSET_HEADER_BYTES, "big")
        await self.nc.publish(subjects.console_out(self.agent_id, self.session_id), header + chunk)

    async def publish_ready(self) -> None:
        await self.publish_event(ConsoleEvent(type=ConsoleEventType.READY, cols=self.cols, rows=self.rows))

    async def publish_event(self, event: ConsoleEvent) -> None:
        await self.nc.publish(subjects.console_evt(self.agent_id, self.session_id), msgspec.json.encode(event))

    async def tear_down(self) -> None:
        """Stop listening, end the process and say how the session ended.

        Every step is attempted whatever happened to the one before it: a session that
        fails to hang up its shell must still stop listening and still report, or the
        audit row stays open and the next tab talks to a ghost.
        """
        for subscription in self.subscriptions:
            try:
                await subscription.unsubscribe()
            except Exception:
                log.debug("Console %s: unsubscribe failed", self.session_id, exc_info=True)
        self.subscriptions = []

        exit_code: int | None = None
        if self.exec_id is not None:
            try:
                await self.docker.run_command(self.container_id, [
                    "sh", "-c", f"kill -HUP -- -$(cat {self.pid_file}) 2>/dev/null; rm -f {self.pid_file}",
                ])
                exit_code = (await self.docker.inspect_exec(self.exec_id)).exit_code
            except Exception:
                log.warning("Console %s: could not hang up its process", self.session_id, exc_info=True)
        if self.stream is not None:
            await self.stream.close()

        await self.publish_event(ConsoleEvent(type=ConsoleEventType.EXIT, reason=self.end_reason, exit_code=exit_code))
