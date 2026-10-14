"""The agent's end of a bridge: starting one, asking it things, and giving up on it.

What is worth testing here is not the happy path — it is the stream. Docker frames what a
process without a terminal writes, a traceback can arrive between two answers, and a reply
that does not belong to the question just asked means the session is out of step and must
not be used again as if it were fine.
"""

from __future__ import annotations

import json

import pytest

from dooservice_docker.stream import ExecStream
from dooservice_models import BRIDGE_DIR
from dooservice_sdk.bridge import BridgeMode, BridgeSession, BridgeSpec, FrameReader
from dooservice_sdk.errors import (
    BridgeClosedError,
    BridgeStartFailedError,
    BridgeVerbFailedError,
    BridgeVerbNotAvailableError,
)

from .offline_docker import OfflineDocker

GREETING = {
    "ready": True,
    "odoo_version": "19.0",
    "database": "acme_erp",
    "mode": "read",
    "verbs": ["ping", "search_read", "shutdown", "test_begin", "test_end"],
}


class Frames:
    @staticmethod
    def of(payload: dict, stream: int = 1) -> bytes:
        body = (json.dumps(payload) + "\n").encode()
        return bytes([stream, 0, 0, 0]) + len(body).to_bytes(4, "big") + body

    @staticmethod
    def noise(text: str) -> bytes:
        body = text.encode()
        return bytes([2, 0, 0, 0]) + len(body).to_bytes(4, "big") + body


class FakeStream(ExecStream):
    """Answers what the test scripted, framed the way Docker frames it."""

    def __init__(self, answers: dict | None = None, greeting: dict | None = GREETING) -> None:
        self.answers = answers or {}
        self.pending = bytearray(Frames.of(greeting) if greeting else b"")
        self.sent: list[dict] = []
        self.closed = False

    async def write(self, data: bytes) -> None:
        request = json.loads(data)
        self.sent.append(request)
        scripted = self.answers.get(request["verb"], {"ok": True, "result": {"pong": True}})
        answer = {"id": scripted.pop("id", request["id"]), **scripted}
        self.pending.extend(Frames.of(answer))

    async def read(self, limit: int) -> bytes:
        chunk = bytes(self.pending[:limit])
        del self.pending[:limit]
        return chunk

    async def close(self) -> None:
        self.closed = True


class FakeDocker(OfflineDocker):
    def __init__(self, stream: FakeStream) -> None:
        super().__init__()
        self.stream = stream
        self.started: dict = {}
        self.exec: dict = {}
        self.removed: list[str] = []

    async def run_hardened(
        self,
        image: str,
        name: str,
        *,
        user: str,
        environment: dict[str, str],
        volumes: dict[str, dict[str, str]],
        network: str,
        labels: dict[str, str],
        tmpfs: dict[str, str],
        mem_limit: str,
        nano_cpus: int,
        pids_limit: int,
        working_dir: str,
        command: list[str] | None = None,
    ) -> str:
        self.started = {
            "image": image,
            "name": name,
            "user": user,
            "environment": environment,
            "volumes": volumes,
            "network": network,
            "labels": labels,
            "tmpfs": tmpfs,
            "mem_limit": mem_limit,
            "nano_cpus": nano_cpus,
            "pids_limit": pids_limit,
            "working_dir": working_dir,
            "command": command,
        }
        return "container-1"

    async def create_exec(
        self, container_id: str, command: list[str], environment: dict[str, str], tty: bool = True
    ) -> str:
        self.exec = {"container": container_id, "command": command, "environment": environment, "tty": tty}
        return "exec-1"

    async def open_exec_stream(self, exec_id: str, tty: bool = True) -> FakeStream:
        self.exec["stream_tty"] = tty
        return self.stream

    async def remove_container(self, container_id: str, force: bool = False, volumes: bool = True) -> None:
        self.removed.append(container_id)


def spec(mode: BridgeMode = BridgeMode.READ) -> BridgeSpec:
    return BridgeSpec(
        image="ghcr.io/dooservice/dooservice-odoo:19.0",
        database="acme_erp",
        config_dir="/srv/projects/acme/prod/config",
        config_file="/etc/odoo/odoo.conf",
        mode=mode,
        addons_dir="/srv/projects/acme/prod/addons",
    )


async def opened(answers: dict | None = None, greeting: dict | None = GREETING):
    stream = FakeStream(answers, greeting)
    docker = FakeDocker(stream)
    session = await BridgeSession.start(docker, spec())
    return session, docker, stream


async def test_a_bridge_starts_without_a_terminal_and_says_what_it_booted() -> None:
    """With a terminal Docker would merge stderr into the answers and rewrite line ends:
    a protocol asks for the framed stream instead."""
    session, docker, _ = await opened()

    assert docker.exec["tty"] is False
    assert docker.exec["stream_tty"] is False
    assert session.odoo_version == "19.0"
    assert "search_read" in session.verbs


async def test_the_container_gets_the_runtime_and_the_environment_s_own_configuration() -> None:
    _, docker, _ = await opened()

    volumes = docker.started["volumes"]
    assert volumes[BridgeSession.source_runtime_dir()] == {"bind": BRIDGE_DIR, "mode": "ro"}
    assert volumes["/srv/projects/acme/prod/config"] == {"bind": "/etc/odoo", "mode": "ro"}
    assert volumes["/srv/projects/acme/prod/addons"]["mode"] == "ro"
    assert docker.started["command"][0] == "sleep"


async def test_the_payload_is_told_which_database_and_which_mode() -> None:
    _, docker, _ = await opened()

    command = docker.exec["command"]
    assert command[:2] == ["python3", f"{BRIDGE_DIR}/payload.py"]
    assert command[command.index("--database") + 1] == "acme_erp"
    assert command[command.index("--mode") + 1] == "read"
    assert json.loads(command[command.index("--limits") + 1])["max_rows"] > 0


async def test_a_call_carries_its_arguments_and_returns_the_result() -> None:
    session, _, stream = await opened({"search_read": {"ok": True, "result": {"rows": [{"id": 1}], "total": 1}}})

    answer = await session.call("search_read", model="account.tax", limit=5)

    assert stream.sent[0]["verb"] == "search_read"
    assert stream.sent[0]["args"] == {"model": "account.tax", "limit": 5}
    assert answer["rows"] == [{"id": 1}]


async def test_a_refused_verb_arrives_as_an_error_with_its_reason() -> None:
    session, _, _ = await opened(
        {"search_read": {"ok": False, "error": {"kind": "unknown_model", "message": "sale.order does not exist"}}}
    )

    with pytest.raises(BridgeVerbFailedError) as raised:
        await session.call("search_read", model="sale.order")

    assert raised.value.kind == "unknown_model"


async def test_a_verb_the_bridge_never_announced_is_not_even_sent() -> None:
    """A read bridge has no `create`, and the agent knows it from the greeting: there is
    no reason to send the request and wait to be told."""
    session, _, stream = await opened()

    with pytest.raises(BridgeVerbNotAvailableError):
        await session.call("create", model="account.tax", values={})

    assert stream.sent == []


async def test_an_answer_that_belongs_to_another_question_ends_the_session() -> None:
    session, _, _ = await opened({"ping": {"ok": True, "result": {}, "id": 99}})

    with pytest.raises(BridgeClosedError):
        await session.call("ping")

    with pytest.raises(BridgeClosedError):
        await session.call("ping")


async def test_a_bridge_that_never_greets_is_not_left_running() -> None:
    stream = FakeStream(greeting=None)
    docker = FakeDocker(stream)

    with pytest.raises(BridgeStartFailedError):
        await BridgeSession.start(docker, spec())

    assert docker.removed == ["container-1"]


async def test_closing_asks_the_payload_to_stop_and_removes_the_container() -> None:
    session, docker, stream = await opened()

    await session.close()

    assert stream.sent[-1]["verb"] == "shutdown"
    assert stream.closed is True
    assert docker.removed == ["container-1"]


async def test_a_script_rolls_back_even_when_the_body_fails() -> None:
    """Whatever a test did, it is undone: the environment it ran against has to be the
    same afterwards, because in production it is the customer's."""
    session, _, stream = await opened()

    with pytest.raises(RuntimeError):
        async with session.script():
            raise RuntimeError("the assertion blew up")

    assert [request["verb"] for request in stream.sent] == ["test_begin", "test_end"]


async def test_a_traceback_on_the_other_stream_does_not_corrupt_an_answer() -> None:
    """Odoo logs to stderr while it works. Framing is what keeps that out of the JSON."""
    stream = FakeStream()
    stream.pending = bytearray(
        Frames.noise("WARNING odoo.modules.loading: some module is late\n")
        + Frames.of(GREETING)
        + Frames.noise("more logging")
    )
    docker = FakeDocker(stream)

    session = await BridgeSession.start(docker, spec())

    assert session.odoo_version == "19.0"


async def test_frames_split_across_reads_are_put_back_together() -> None:
    """A frame can arrive in pieces, and half a header is not a message."""

    class Trickle:
        def __init__(self, data: bytes) -> None:
            self.data = data

        async def read(self, limit: int) -> bytes:
            chunk, self.data = self.data[:3], self.data[3:]
            return chunk

    reader = FrameReader(Trickle(Frames.of({"id": 1, "ok": True, "result": {"pong": True}})), chunk=3)

    line = await reader.line()

    assert json.loads(line)["result"] == {"pong": True}
