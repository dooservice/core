"""A terminal session between a process and a browser.

What is pinned here is what fails silently when it is wrong: output lost or shown
twice, a program that floods a slow browser until the server cuts it off, a shell left
running inside the container after its tab is gone, and a session whose audit row
never learns that it ended.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import uuid

import msgspec
from nats.aio.client import Client
from nats.aio.msg import Msg
import pytest

from dooservice_docker.stream import ExecStream
from dooservice_models import Environment, EnvironmentMode, EnvironmentState, ExecStatus
from dooservice_protocol import ConsoleEvent, ConsoleEventType, ConsoleOpenArgs
from dooservice_sdk import DooServiceSDK
from dooservice_sdk.bootstrap import PgDogConfig, PostgresProvisioning
from dooservice_sdk.config import Config
from dooservice_sdk.console import (
    ConsoleManager,
    ConsoleSession,
    EndReason,
    session as session_module,
)
from dooservice_sdk.console.bus import MessageHandler
from dooservice_sdk.console.target import OperatorTarget
from dooservice_sdk.environments.service import EnvironmentService
from dooservice_sdk.errors import ConsoleLimitReachedError, ConsoleNotAllowedError, EnvironmentNotRunningError
from dooservice_sdk.jobs.context import JobContext
from dooservice_sdk.jobs.handlers.console import ConsoleOpen

from .offline_docker import OfflineDocker

AGENT = "agent-7"


class FakeSubscription:
    def __init__(self, bus: FakeBus, subject: str) -> None:
        self.bus = bus
        self.subject = subject

    async def unsubscribe(self) -> None:
        self.bus.callbacks.pop(self.subject, None)


class FakeBus:
    """A NATS connection that delivers to its own subscribers and records the rest."""

    def __init__(self) -> None:
        self.callbacks: dict[str, MessageHandler] = {}
        self.published: list[tuple[str, bytes]] = []

    async def subscribe(self, subject: str, *, cb: MessageHandler) -> FakeSubscription:
        self.callbacks[subject] = cb
        return FakeSubscription(self, subject)

    async def publish(self, subject: str, payload: bytes) -> None:
        self.published.append((subject, payload))

    async def send(self, subject: str, payload: bytes) -> None:
        await self.callbacks[subject](Msg(_client=Client(), subject=subject, data=payload))

    def events(self) -> list[ConsoleEvent]:
        return [
            msgspec.json.decode(data, type=ConsoleEvent) for subject, data in self.published if subject.endswith(".evt")
        ]

    def output(self) -> list[tuple[int, bytes]]:
        return [
            (int.from_bytes(data[:8], "big"), data[8:]) for subject, data in self.published if subject.endswith(".out")
        ]


class FakeStream(ExecStream):
    def __init__(self) -> None:
        self.pending: asyncio.Queue[bytes] = asyncio.Queue()
        self.written: list[bytes] = []
        self.reads = 0
        self.closed = False

    async def read(self, limit: int) -> bytes:
        self.reads += 1
        return await self.pending.get()

    async def write(self, data: bytes) -> None:
        self.written.append(data)

    async def close(self) -> None:
        self.closed = True


class FakeTarget(OperatorTarget):
    """Where the session runs, reduced to what the session asks of it."""

    def __init__(self) -> None:
        self.released = False

    async def prepare(self) -> str:
        return "operator_1"

    def command(self) -> list[str]:
        return ["bash", "-l"]

    async def release(self) -> None:
        self.released = True


class FakeDocker(OfflineDocker):
    def __init__(self) -> None:
        super().__init__()
        self.stream = FakeStream()
        self.resizes: list[tuple[int, int]] = []

    async def create_exec(
        self, container_id: str, command: list[str], environment: dict[str, str], tty: bool = True
    ) -> str:
        return "exec-1"

    async def open_exec_stream(self, exec_id: str, tty: bool = True) -> FakeStream:
        return self.stream

    async def resize_exec(self, exec_id: str, cols: int, rows: int) -> None:
        self.resizes.append((cols, rows))

    async def inspect_exec(self, exec_id: str) -> ExecStatus:
        return ExecStatus(running=False, exit_code=0)


def subject(kind: str, session_id: str = "s1") -> str:
    return f"console.{AGENT}.{session_id}.{kind}"


async def started(
    bus: FakeBus,
    docker: FakeDocker,
    target: FakeTarget | None = None,
) -> tuple[ConsoleSession, asyncio.Task]:
    session = ConsoleSession("s1", AGENT, bus, docker, target or FakeTarget(), 80, 24)
    await session.listen()
    task = asyncio.create_task(session.run())
    await asyncio.sleep(0.01)
    return session, task


async def settle() -> None:
    await asyncio.sleep(0.02)


async def test_it_announces_itself_ready_at_the_size_it_was_asked_for() -> None:
    bus, docker = FakeBus(), FakeDocker()
    session, task = await started(bus, docker)

    assert bus.events()[0] == ConsoleEvent(type=ConsoleEventType.READY, cols=80, rows=24)
    assert docker.resizes == [(80, 24)]
    session.finish(EndReason.CLOSED)
    await task


async def test_output_is_numbered_by_byte_offset() -> None:
    bus, docker = FakeBus(), FakeDocker()
    session, task = await started(bus, docker)

    await docker.stream.pending.put(b"hola ")
    await docker.stream.pending.put(b"mundo")
    await settle()

    assert bus.output() == [(0, b"hola "), (5, b"mundo")]
    session.finish(EndReason.CLOSED)
    await task


async def test_keystrokes_reach_the_process() -> None:
    bus, docker = FakeBus(), FakeDocker()
    session, task = await started(bus, docker)

    await bus.send(subject("in"), b"ls\r")

    assert docker.stream.written == [b"ls\r"]
    session.finish(EndReason.CLOSED)
    await task


async def test_too_much_unacknowledged_output_stops_the_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    """The program blocks on its next write instead of flooding a slow browser."""
    monkeypatch.setattr(session_module, "CONSOLE_UNACKED_WINDOW_BYTES", 10)
    bus, docker = FakeBus(), FakeDocker()
    session, task = await started(bus, docker)

    await docker.stream.pending.put(b"x" * 11)
    await docker.stream.pending.put(b"y")
    await settle()
    assert bus.output() == [(0, b"x" * 11)]

    await bus.send(subject("ctl"), b'{"type":"ack","offset":11}')
    await settle()
    assert bus.output()[-1] == (11, b"y")
    session.finish(EndReason.CLOSED)
    await task


async def test_a_reconnecting_browser_gets_what_it_missed() -> None:
    bus, docker = FakeBus(), FakeDocker()
    session, task = await started(bus, docker)
    await docker.stream.pending.put(b"abcdef")
    await settle()
    bus.published.clear()

    await bus.send(subject("ctl"), b'{"type":"resume","offset":2}')

    assert bus.output() == [(2, b"cdef")]
    assert ConsoleEventType.RESET not in [event.type for event in bus.events()]
    session.finish(EndReason.CLOSED)
    await task


async def test_output_older_than_what_is_kept_resets_the_screen(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(session_module, "CONSOLE_REPLAY_BYTES", 4)
    bus, docker = FakeBus(), FakeDocker()
    session, task = await started(bus, docker)
    await docker.stream.pending.put(b"abcdef")
    await settle()
    bus.published.clear()

    await bus.send(subject("ctl"), b'{"type":"resume","offset":0}')

    assert ConsoleEvent(type=ConsoleEventType.RESET, offset=2) in bus.events()
    assert bus.output() == [(2, b"cdef")]
    session.finish(EndReason.CLOSED)
    await task


async def test_a_resize_reaches_the_terminal() -> None:
    bus, docker = FakeBus(), FakeDocker()
    session, task = await started(bus, docker)

    await bus.send(subject("ctl"), b'{"type":"resize","cols":120,"rows":40}')

    assert docker.resizes[-1] == (120, 40)
    session.finish(EndReason.CLOSED)
    await task


async def test_closing_cleans_up_and_reports_why() -> None:
    bus, docker, target = FakeBus(), FakeDocker(), FakeTarget()
    _, task = await started(bus, docker, target)

    await bus.send(subject("ctl"), b'{"type":"close"}')
    await task

    assert target.released
    assert docker.stream.closed
    assert bus.callbacks == {}
    assert bus.events()[-1] == ConsoleEvent(type=ConsoleEventType.EXIT, reason=EndReason.CLOSED, exit_code=0)


async def test_a_process_that_exits_ends_the_session() -> None:
    bus, docker = FakeBus(), FakeDocker()
    _, task = await started(bus, docker)

    await docker.stream.pending.put(b"")
    await asyncio.wait_for(task, 1)

    assert bus.events()[-1].reason == EndReason.EXITED


async def test_a_browser_that_stops_pinging_is_let_go(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(session_module, "CONSOLE_PING_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(session_module, "CONSOLE_WATCHDOG_INTERVAL_SECONDS", 0.02)
    bus, docker = FakeBus(), FakeDocker()
    _, task = await started(bus, docker)

    await asyncio.wait_for(task, 1)

    assert bus.events()[-1].reason == EndReason.ABANDONED


async def test_opening_is_answered_before_the_session_is_ready() -> None:
    bus, docker = FakeBus(), FakeDocker()
    manager = ConsoleManager(AGENT, bus, docker)

    args = ConsoleOpenArgs(session_id="s1", environment_id=str(uuid.uuid4()))

    result = await manager.open(args, FakeTarget())

    assert result == {"accepted": True}
    assert subject("in") in bus.callbacks
    again = await manager.open(args, FakeTarget())
    assert again == {"accepted": True}
    await manager.shutdown()


async def test_a_server_holds_only_so_many_consoles(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("dooservice_sdk.console.manager.CONSOLE_MAX_SESSIONS", 1)
    manager = ConsoleManager(AGENT, FakeBus(), FakeDocker())
    first = ConsoleOpenArgs(session_id="s1", environment_id="e")
    second = ConsoleOpenArgs(session_id="s2", environment_id="e")
    await manager.open(first, FakeTarget())

    with pytest.raises(ConsoleLimitReachedError):
        await manager.open(second, FakeTarget())
    await manager.shutdown()


class OneEnvironment(EnvironmentService):
    def __init__(self, environment: Environment, docker: OfflineDocker, tmp_path: Path) -> None:
        super().__init__(docker, PgDogConfig(docker, tmp_path / "pgdog"), PostgresProvisioning(docker), tmp_path)
        self.environment = environment

    async def get(self, environment_id: uuid.UUID) -> Environment:
        return self.environment


class ServerWith(DooServiceSDK):
    """An agent whose only environment is the one a test names."""

    def __init__(self, environment: Environment, tmp_path: Path) -> None:
        super().__init__(Config(data_dir=tmp_path))
        self.one = OneEnvironment(environment, OfflineDocker(), tmp_path)

    @property
    def environments(self) -> EnvironmentService:
        return self.one


async def nothing(stage: str, pct: int) -> None:
    pass


def open_context(environment: Environment, tmp_path: Path) -> JobContext:
    args = {"session_id": "s1", "environment_id": str(environment.id)}
    consoles = ConsoleManager(AGENT, FakeBus(), FakeDocker())
    return JobContext(args=args, sdk=ServerWith(environment, tmp_path), progress=nothing, consoles=consoles)


def an_environment(mode: EnvironmentMode, state: EnvironmentState) -> Environment:
    return Environment(
        id=uuid.uuid4(), name="shop", project_id=uuid.uuid4(), mode=mode, runtime_state=state, container_id="odoo_1"
    )


async def test_production_is_refused_by_the_agent_too(tmp_path: Path) -> None:
    environment = an_environment(EnvironmentMode.PRODUCTION, EnvironmentState.RUNNING)

    with pytest.raises(ConsoleNotAllowedError):
        await ConsoleOpen().run(open_context(environment, tmp_path))


async def test_a_stopped_environment_cannot_be_opened(tmp_path: Path) -> None:
    environment = an_environment(EnvironmentMode.DEVELOPMENT, EnvironmentState.STOPPED)

    with pytest.raises(EnvironmentNotRunningError):
        await ConsoleOpen().run(open_context(environment, tmp_path))
