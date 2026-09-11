"""An interactive exec against a real daemon.

What is worth proving here cannot be faked: that the upgraded connection carries
keystrokes in and output out, that a resize reaches the terminal the process sees,
and that the stream ends when the process does.
"""

from __future__ import annotations

import asyncio
import uuid

import docker
import pytest

from dooservice_docker import DockerClient

pytestmark = pytest.mark.docker

IMAGE = "alpine:3.20"
TERMINAL = {"TERM": "xterm-256color", "LANG": "C.UTF-8"}


@pytest.fixture
def container():
    daemon = docker.from_env()
    daemon.images.pull(IMAGE)
    started = daemon.containers.run(IMAGE, ["sleep", "120"], detach=True, name=f"console-test-{uuid.uuid4().hex[:8]}")
    yield started.id
    started.remove(force=True)
    daemon.close()


async def read_until(stream, marker: bytes, timeout: float = 10.0) -> bytes:
    seen = b""
    async with asyncio.timeout(timeout):
        while marker not in seen:
            chunk = await stream.read(4096)
            if not chunk:
                break
            seen += chunk
    return seen


async def test_keystrokes_go_in_and_output_comes_out(container: str) -> None:
    client = DockerClient()
    exec_id = await client.create_exec(container, ["sh"], TERMINAL)
    stream = await client.open_exec_stream(exec_id)

    await stream.write(b"echo hola-$((40+2))\n")

    assert b"hola-42" in await read_until(stream, b"hola-42")
    await stream.close()


async def test_a_resize_reaches_the_terminal(container: str) -> None:
    client = DockerClient()
    exec_id = await client.create_exec(container, ["sh"], TERMINAL)
    stream = await client.open_exec_stream(exec_id)
    await client.resize_exec(exec_id, cols=123, rows=45)

    await stream.write(b"stty size\n")

    assert b"45 123" in await read_until(stream, b"45 123")
    await stream.close()


async def test_the_stream_ends_when_the_process_exits(container: str) -> None:
    client = DockerClient()
    exec_id = await client.create_exec(container, ["sh"], TERMINAL)
    stream = await client.open_exec_stream(exec_id)

    await stream.write(b"exit 7\n")
    async with asyncio.timeout(10):
        while await stream.read(4096):
            pass

    status = await client.inspect_exec(exec_id)
    assert status.running is False
    assert status.exit_code == 7
