"""Lo que el agente monta para un turno de sesión, sin llegar a hablar con ningún modelo.

El camino entero —argumentos del trabajo, servicio, puente, contenedor del corredor— no
tenía ninguna prueba, y se rompió por dos sitios a la vez cuando la cuenta del modelo pasó
a ser de la organización: el `Turn` seguía recibiendo una clave suelta mientras quien lo
construye ya le pasaba la cuenta entera. El error no se veía hasta abrir una sesión.
"""

from __future__ import annotations

import json
from pathlib import Path

from dooservice_sdk.jobs.handlers.sessions import account_of
from dooservice_sdk.sessions.service import Account, SessionService
from dooservice_sdk.sessions.turn import Turn


class FakeStream:
    """Un corredor que contesta lo que le diga la prueba y anota lo que le mandan."""

    def __init__(self, replies: list[dict]) -> None:
        self.pending = bytearray()
        for reply in replies:
            self.pending.extend(self.framed(reply))
        self.sent: list[dict] = []
        self.closed = False

    @staticmethod
    def framed(payload: dict) -> bytes:
        body = (json.dumps(payload) + "\n").encode()
        return bytes([1, 0, 0, 0]) + len(body).to_bytes(4, "big") + body

    async def write(self, data: bytes) -> None:
        self.sent.append(json.loads(data))

    async def read(self, limit: int) -> bytes:
        chunk = bytes(self.pending[:limit])
        del self.pending[:limit]
        return chunk

    async def close(self) -> None:
        self.closed = True


class FakeDocker:
    def __init__(self, stream: FakeStream) -> None:
        self.stream = stream
        self.started: dict = {}
        self.removed: list[str] = []

    async def run_hardened(self, **kwargs) -> str:
        self.started = kwargs
        return "runner-1"

    async def create_exec(self, container_id: str, command: list, environment: dict, tty: bool = True) -> str:
        return "exec-1"

    async def open_exec_stream(self, exec_id: str, tty: bool = True) -> FakeStream:
        return self.stream

    async def remove_container(self, container_id: str, force: bool = False) -> None:
        self.removed.append(container_id)


class FakeBridge:
    async def call(self, verb: str, **args):
        return {"records": []}

    async def close(self) -> None:
        return None


def an_account() -> Account:
    return Account(provider="anthropic", api_key="sk-test-0000abcd", model="claude-sonnet-5")


async def test_the_account_of_the_organization_reaches_the_runner_and_nothing_else_does() -> None:
    """La clave viaja con el trabajo y muere con el contenedor: no se escribe en disco."""
    stream = FakeStream([{"evt": "plan", "tasks": ["Configurar la empresa"]}])
    docker = FakeDocker(stream)
    turn = Turn(docker, Path("/srv/projects"), an_account())

    outcome = await turn.converse(FakeBridge(), {"question": "¿por dónde empiezo?"})

    assert outcome.plan == ["Configurar la empresa"]
    opening = stream.sent[0]
    assert opening["provider"] == "anthropic"
    assert opening["model"] == "claude-sonnet-5"
    assert opening["api_key"] == "sk-test-0000abcd"
    assert docker.started["environment"]["DOOSERVICE_API_KEY"] == "sk-test-0000abcd"
    assert docker.started["volumes"] == {}, "el corredor no monta nada del servidor"
    assert docker.removed == ["runner-1"]


async def test_the_service_builds_a_turn_with_the_account_it_was_given() -> None:
    """Lo que se rompió: el servicio pasaba la cuenta y el turno esperaba una clave."""
    service = SessionService(FakeDocker(FakeStream([])), Path("/srv/projects"))

    turn = service.turn(an_account())

    assert turn.account.model == "claude-sonnet-5"


def test_the_account_a_job_carries_is_the_one_the_sdk_expects() -> None:
    class Carried:
        provider = "openai"
        api_key = "sk-other"
        model = "gpt-5.2"

    assert account_of(Carried()) == Account(provider="openai", api_key="sk-other", model="gpt-5.2")


async def test_a_runner_that_dies_without_answering_is_an_outcome_and_not_a_hang() -> None:
    stream = FakeStream([])
    turn = Turn(FakeDocker(stream), Path("/srv/projects"), an_account())

    outcome = await turn.converse(FakeBridge(), {"question": "¿por dónde empiezo?"})

    assert outcome.error != ""
    assert outcome.plan == []
