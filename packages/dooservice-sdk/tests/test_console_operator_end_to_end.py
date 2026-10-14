"""An operator console through a real NATS server, in a real operator container.

Needs the operator image on this machine:

    docker pull ghcr.io/dooservice/dooservice-operator:19.0

It proves what only the real thing can: that the container is locked down, that the
`dooservice` command inside reaches the agent and nothing else, that a commit made in
the console stays in the environment's copy and never reaches the remote, that deploys
wait while the console is open — and that closing it leaves no container, network or
socket behind and hands the working copy back.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

import docker
import docker.errors
from dooservice_transport.subjects import Subjects
import msgspec
import nats
from nats.aio.client import Client as NatsClient
import pytest

from dooservice_docker import DockerClient
from dooservice_models.constants import ODOO_ADDONS_DIR
from dooservice_protocol import ConsoleEvent, ConsoleEventType, ConsoleOpenArgs, ConsoleTool
from dooservice_sdk.console import ConsoleManager, OperatorImages, OperatorWorkspace
from dooservice_sdk.console.control import ControlServer
from dooservice_sdk.console.working_copy import WorkingCopyGuard
from dooservice_sdk.errors import EnvironmentHeldError

pytestmark = pytest.mark.docker

AGENT = "agent-e2e"
IMAGE = "ghcr.io/dooservice/dooservice-operator"
VERSION = "19.0"
ENVIRONMENT = str(uuid.uuid4())
ESCAPE = "\x1b["
ESCAPE_PARAMETERS = frozenset("0123456789;?")


class Screen:
    """What a terminal shows, without the escape sequences that colour and move it."""

    @staticmethod
    def plain(text: str) -> str:
        shown, position = [], 0
        while (start := text.find(ESCAPE, position)) != -1:
            shown.append(text[position:start])
            end = start + len(ESCAPE)
            while end < len(text) and text[end] in ESCAPE_PARAMETERS:
                end += 1
            if end < len(text) and text[end].isascii() and text[end].isalpha():
                position = end + 1
            else:
                shown.append(text[start:end])
                position = end
        shown.append(text[position:])
        return "".join(shown)


@pytest.fixture
def daemon():
    client = docker.from_env()
    try:
        client.images.get(f"{IMAGE}:{VERSION}")
    except docker.errors.ImageNotFound:
        pytest.skip(f"{IMAGE}:{VERSION} is not built")
    yield client
    client.close()


@pytest.fixture
def nats_url(daemon):
    server = daemon.containers.run(
        "nats:2.14",
        detach=True,
        ports={"4222/tcp": None},
        name=f"console-nats-{uuid.uuid4().hex[:8]}",
    )
    server.reload()
    port = server.ports["4222/tcp"][0]["HostPort"]
    yield f"nats://127.0.0.1:{port}"
    server.remove(force=True)


@pytest.fixture
def containers(daemon, monkeypatch: pytest.MonkeyPatch):
    """The environment's Odoo and a pgdog, both stand-ins that only need to exist."""
    daemon.images.pull("alpine:3.20")
    suffix = uuid.uuid4().hex[:8]
    odoo = daemon.containers.run("alpine:3.20", ["sleep", "300"], detach=True, name=f"console-odoo-{suffix}")
    pgdog = daemon.containers.run("alpine:3.20", ["sleep", "300"], detach=True, name=f"console-pgdog-{suffix}")
    monkeypatch.setattr("dooservice_sdk.console.sidecar.PGDOG_CONTAINER_NAME", pgdog.name)
    monkeypatch.setattr("dooservice_sdk.console.sidecar.OPERATOR_IMAGE", IMAGE)
    monkeypatch.setattr(ControlServer, "SOCKET_MODE", 0o666)
    yield odoo
    odoo.remove(force=True)
    pgdog.remove(force=True)


def run_as_root(daemon, path: Path, command: str) -> None:
    daemon.containers.run("alpine:3.20", ["sh", "-c", command], volumes={str(path): {"bind": "/w"}}, remove=True)


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repositories(tmp_path: Path, daemon, monkeypatch: pytest.MonkeyPatch):
    """A remote and the environment's working copy. The test is not root, so lending and
    taking back the copy change owners from a root container, as the agent would itself."""
    remote = tmp_path / "remote.git"
    git("init", "-q", "--bare", "-b", "main", str(remote), cwd=tmp_path)
    seed = tmp_path / "seed"
    git("clone", "-q", str(remote), str(seed), cwd=tmp_path)
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "first", cwd=seed)
    git("push", "-q", "origin", "HEAD:main", cwd=seed)
    projects = tmp_path / "projects"
    addons = projects / "shop" / "dev" / "addons"
    addons.parent.mkdir(parents=True)
    git("clone", "-q", str(remote), str(addons), cwd=tmp_path)
    me = f"{os.getuid()}:{os.getgid()}"

    class RootlessGuard(WorkingCopyGuard):
        def __init__(self, addons_dir: Path) -> None:
            super().__init__(addons_dir, console_owner=(os.getuid(), os.getgid()))

        def lend(self) -> None:
            run_as_root(daemon, self.addons_dir, "chown -R 1500:1500 /w")

        def reclaim(self, remote_url: str | None) -> None:
            run_as_root(daemon, self.addons_dir, f"chown -R {me} /w")
            super().reclaim(remote_url)

    monkeypatch.setattr("dooservice_sdk.console.target.WorkingCopyGuard", RootlessGuard)
    yield remote, addons
    run_as_root(daemon, tmp_path, f"chown -R {me} /w")


async def connect(url: str) -> NatsClient:
    async with asyncio.timeout(10):
        while True:
            try:
                return await nats.connect(url, max_reconnect_attempts=0)
            except Exception:
                await asyncio.sleep(0.2)


async def test_an_operator_console_is_locked_down_and_cleans_up(
    nats_url,
    containers,
    repositories,
    tmp_path: Path,
    daemon,
) -> None:
    remote, addons = repositories
    agent = await connect(nats_url)
    browser = await connect(nats_url)

    async def versions() -> set[str]:
        return {VERSION}

    images = OperatorImages(DockerClient(), versions)
    images.present.add(VERSION)
    consoles = Path(tempfile.mkdtemp(prefix="dsc-"))
    manager = ConsoleManager(AGENT, agent, DockerClient(), consoles, images)
    session_id = uuid.uuid4().hex

    screen = bytearray()
    ready, done, ended = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def on_output(message) -> None:
        screen.extend(message.data[8:])
        if b"FIN-42" in screen:
            done.set()

    async def on_event(message) -> None:
        event = msgspec.json.decode(message.data, type=ConsoleEvent)
        if event.type == ConsoleEventType.READY:
            ready.set()
        if event.type == ConsoleEventType.EXIT:
            ended.set()

    await browser.subscribe(Subjects.console_out(AGENT, session_id), cb=on_output)
    await browser.subscribe(Subjects.console_evt(AGENT, session_id), cb=on_event)

    workspace = OperatorWorkspace(
        environment_id=ENVIRONMENT,
        environment_name="dev",
        project_name="shop",
        stage="development",
        odoo_version=VERSION,
        server="e2e",
        branch="main",
        build_url="https://dev.shop.test",
        database="db",
        database_user="u",
        database_password="p",
        database_host="pgdog",
        database_port=6432,
        addons_path=[],
        addons_dir=str(addons),
        filestore_volume=f"console-filestore-{session_id[:8]}",
        environment_container=containers.id,
    )
    try:
        args = ConsoleOpenArgs(
            session_id=session_id,
            environment_id=ENVIRONMENT,
            tool=ConsoleTool.SHELL,
            cols=120,
            rows=40,
        )
        await manager.open(args, manager.operator_target(args, workspace, str(remote)))
        await browser.publish(Subjects.console_ctl(AGENT, session_id), b'{"type":"resume","offset":0}')
        await asyncio.wait_for(ready.wait(), 60)

        with pytest.raises(EnvironmentHeldError):
            async with manager.holds.deploying(ENVIRONMENT):
                pass

        script = (
            "id -u; grep CapEff /proc/self/status; grep NoNewPrivs /proc/self/status; "
            "touch /usr/x 2>&1 | tail -1; ls /var/run/docker.sock 2>&1 | tail -1; "
            "cp /bin/true /tmp/probe && /tmp/probe && echo TMP-EXEC-OK; "
            "dooservice status; "
            f"git -c user.name=e2e -c user.email=e2e@t -C {ODOO_ADDONS_DIR} commit -q --allow-empty -m from-console; "
            f"git -C {ODOO_ADDONS_DIR} push origin HEAD:main 2>&1 | tail -1; "
            "echo FIN-$((6*7))\n"
        )
        await browser.publish(Subjects.console_in(AGENT, session_id), script.encode())
        await asyncio.wait_for(done.wait(), 60)
        text = Screen.plain(screen.decode(errors="replace")).replace("\r", "")

        assert "Estás en" in text
        assert "1500" in text.splitlines()
        assert "CapEff:\t0000000000000000" in text
        assert "NoNewPrivs:\t1" in text
        assert "Read-only file system" in text
        assert "No such file or directory" in text
        assert "TMP-EXEC-OK" in text
        assert "dev: running" in text

        await browser.publish(Subjects.console_ctl(AGENT, session_id), b'{"type":"close"}')
        await asyncio.wait_for(ended.wait(), 30)
        await asyncio.wait_for(asyncio.gather(*manager.running), 30)

        assert git("log", "-1", "--format=%s", cwd=addons) == "from-console"
        assert git("log", "-1", "--format=%s", "main", cwd=remote) == "first"
        assert daemon.containers.list(all=True, filters={"label": f"dooservice.console_session={session_id}"}) == []
        assert daemon.networks.list(names=[f"console-{session_id}"]) == []
        assert not (consoles / session_id).exists()
        assert addons.stat().st_uid == os.getuid()
        assert not manager.holds.is_held(ENVIRONMENT)

    finally:
        await manager.shutdown()
        shutil.rmtree(consoles, ignore_errors=True)
        with contextlib.suppress(docker.errors.NotFound):
            daemon.volumes.get(workspace.filestore_volume).remove(force=True)
        await agent.close()
        await browser.close()
