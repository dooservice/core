"""A console session through a real NATS server into a real container.

The unit tests prove the session's bookkeeping. This proves the parts only a real
daemon and a real server can: that a browser speaking nothing but NATS gets a working
shell, and that closing the tab leaves no shell behind in the container.
"""

from __future__ import annotations

import asyncio
import uuid

import docker
from dooservice_transport import subjects
import msgspec
import nats
import pytest

from dooservice_docker import DockerClient
from dooservice_protocol import ConsoleEvent, ConsoleEventType, ConsoleOpenArgs
from dooservice_sdk.console import ConsoleManager

pytestmark = pytest.mark.docker

AGENT = "agent-e2e"


@pytest.fixture
def daemon():
    client = docker.from_env()
    yield client
    client.close()


@pytest.fixture
def nats_url(daemon):
    server = daemon.containers.run(
        "nats:2.14", detach=True, ports={"4222/tcp": None}, name=f"console-nats-{uuid.uuid4().hex[:8]}",
    )
    server.reload()
    port = server.ports["4222/tcp"][0]["HostPort"]
    yield f"nats://127.0.0.1:{port}"
    server.remove(force=True)


@pytest.fixture
def container(daemon):
    daemon.images.pull("alpine:3.20")
    target = daemon.containers.run(
        "alpine:3.20", ["sleep", "300"], detach=True, name=f"console-odoo-{uuid.uuid4().hex[:8]}",
    )
    yield target
    target.remove(force=True)


async def connect(url: str) -> nats.NATS:
    async with asyncio.timeout(10):
        while True:
            try:
                return await nats.connect(url, max_reconnect_attempts=0)
            except Exception:
                await asyncio.sleep(0.2)


async def test_a_browser_gets_a_shell_and_closing_leaves_nothing_behind(nats_url, container) -> None:
    agent = await connect(nats_url)
    browser = await connect(nats_url)
    manager = ConsoleManager(AGENT, agent, DockerClient())
    session_id = uuid.uuid4().hex

    screen = bytearray()
    events: list[ConsoleEvent] = []
    ready, answered, ended = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def on_output(message) -> None:
        screen.extend(message.data[8:])
        if b"desde-nats-42" in screen and b"30 100" in screen:
            answered.set()

    async def on_event(message) -> None:
        event = msgspec.json.decode(message.data, type=ConsoleEvent)
        events.append(event)
        if event.type == ConsoleEventType.READY:
            ready.set()
        if event.type == ConsoleEventType.EXIT:
            ended.set()

    await browser.subscribe(subjects.console_out(AGENT, session_id), cb=on_output)
    await browser.subscribe(subjects.console_evt(AGENT, session_id), cb=on_event)

    args = ConsoleOpenArgs(session_id=session_id, environment_id="e", cols=100, rows=30)
    await manager.open(args, manager.environment_target(session_id, container.id))
    await browser.publish(subjects.console_ctl(AGENT, session_id), b'{"type":"resume","offset":0}')
    await asyncio.wait_for(ready.wait(), 10)

    await browser.publish(subjects.console_in(AGENT, session_id), b"echo desde-nats-$((6*7)); stty size\n")
    await asyncio.wait_for(answered.wait(), 10)

    await browser.publish(subjects.console_ctl(AGENT, session_id), b'{"type":"close"}')
    await asyncio.wait_for(ended.wait(), 10)

    assert events[-1].reason == "closed"
    processes = container.exec_run(["ps", "-o", "args"]).output.decode()
    assert "sh -l" not in processes
    assert manager.sessions == {}

    await agent.close()
    await browser.close()
