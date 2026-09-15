"""AI cases on the agent.

What is pinned here is what would fail quietly: a reader that can write or can read
secrets, the organisation's key left on disk after a turn, events numbered twice across
turns, a runner left behind, and placeholders revealed to a browser for another case.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
import uuid

import msgspec
import pytest

from dooservice_models import EnvironmentMode, RuntimeState
from dooservice_models.constants import CASE_TURN_FILE, CASE_WITHHELD_TABLES
from dooservice_protocol import (
    AiCaseTurnArgs,
    AiProvider,
    CaseEvent,
    CaseEventType,
    ModelPrice,
    RevealRequest,
    RevealResponse,
)
from dooservice_sdk.ai import CaseDirectory, CaseManager, CaseWorkspace, ReadOnlyRole
from dooservice_sdk.errors import (
    CaseBusyError,
    CaseDatabaseError,
    CaseNotAllowedError,
    EnvironmentNotRunningError,
    ProfileNotReadError,
)
from dooservice_sdk.jobs.handlers.ai import AiCaseTurn, AiProfileDiscover

AGENT = "agent-7"


class Result:
    def __init__(self, exit_code: int = 0, output: str = "") -> None:
        self.exit_code = exit_code
        self.output = output


class FakePgDog:
    def __init__(self) -> None:
        self.readers: list[tuple[str, str, str, int]] = []

    async def add_reader(self, database: str, user: str, password: str, pool_size: int) -> None:
        self.readers.append((database, user, password, pool_size))


class FakeLogStream:
    def __init__(self, lines: list[str], gate: asyncio.Event | None) -> None:
        self.pending = lines
        self.gate = gate
        self.closed = False

    async def lines(self):
        for line in self.pending:
            yield line
        if self.gate is not None:
            await self.gate.wait()

    async def close(self) -> None:
        self.closed = True


class FakeDocker:
    def __init__(self, runner_lines: list[str] | None = None, exit_code: int = 0, hold: bool = False) -> None:
        self.commands: list[tuple[str, list[str]]] = []
        self.runner_lines = runner_lines or []
        self.exit_code = exit_code
        self.gate = asyncio.Event() if hold else None
        self.started: list[dict[str, Any]] = []
        self.removed: list[str] = []
        self.networks: list[str] = []
        self.seen_turn: dict | None = None
        self.case_dir: Path | None = None
        self.leftovers: list[tuple[str, dict[str, str]]] = []

    async def run_command(self, container: str, command: list[str]) -> Result:
        self.commands.append((container, command))
        return Result()

    async def image_present(self, image: str) -> bool:
        return True

    async def create_network(self, name: str, labels: dict[str, str]) -> None:
        self.networks.append(name)

    async def connect_container(self, network: str, container: str) -> None:
        pass

    async def disconnect_container(self, network: str, container: str) -> None:
        pass

    async def remove_network(self, name: str) -> None:
        self.networks.remove(name)

    async def run_hardened(self, image: str, name: str, **options: Any) -> str:
        self.started.append({"image": image, "name": name, **options})
        mounted = next(iter(options["volumes"]))
        self.seen_turn = json.loads((Path(mounted) / CASE_TURN_FILE).read_text())
        return "runner-1"

    async def open_log_stream(self, container_id: str, tail: int, follow: bool) -> FakeLogStream:
        return FakeLogStream(self.runner_lines, self.gate)

    async def wait_container(self, container_id: str) -> int:
        return self.exit_code

    async def remove_container(self, container_id: str, force: bool = False) -> None:
        self.removed.append(container_id)

    async def find_containers(self, label: str) -> list[tuple[str, dict[str, str]]]:
        return self.leftovers


class FakeBus:
    def __init__(self) -> None:
        self.callbacks: dict[str, Any] = {}
        self.published: list[tuple[str, bytes]] = []

    async def subscribe(self, subject: str, cb: Any = None) -> None:
        self.callbacks[subject] = cb

    async def publish(self, subject: str, payload: bytes) -> None:
        self.published.append((subject, payload))

    def events(self) -> list[CaseEvent]:
        return [msgspec.json.decode(data, type=CaseEvent) for _, data in self.published]


class RevealMessage:
    def __init__(self, subject: str, texts: list[str]) -> None:
        self.subject = subject
        self.data = msgspec.json.encode(RevealRequest(texts=texts))
        self.answer: RevealResponse | None = None

    async def respond(self, payload: bytes) -> None:
        self.answer = msgspec.json.decode(payload, type=RevealResponse)


def workspace() -> CaseWorkspace:
    return CaseWorkspace(
        environment_id=str(uuid.uuid4()), environment_name="acme", project_name="acme", stage="production",
        odoo_version="18.0", database="db_1a2b3c4d", owner="usr_1a2b3c4d", owner_password="owner-secret",
        database_host="dooservice-pgdog", database_port=6432, language="es",
    )


def turn_args(case_id: str = "case-1") -> AiCaseTurnArgs:
    return AiCaseTurnArgs(
        case_id=case_id, environment_id=str(uuid.uuid4()), text="¿Qué módulos tengo?",
        provider=AiProvider.ANTHROPIC, api_key="sk-ant-secret", model="claude-opus-5",
        price=ModelPrice(input=5, output=25, cache_read=0.5, cache_write=6.25), budget_microusd=1_000_000,
    )


def manager(tmp_path: Path, docker: FakeDocker, bus: FakeBus) -> CaseManager:
    return CaseManager(AGENT, bus, docker, tmp_path, ReadOnlyRole(docker, FakePgDog()))  # type: ignore[arg-type]


async def finish(cases: CaseManager) -> None:
    for _ in range(50):
        if not cases.turns:
            return
        await asyncio.sleep(0.01)
    raise AssertionError("the turn did not finish")


class TestReadOnlyRole:
    async def test_the_reader_can_only_read_and_never_sees_secrets(self) -> None:
        docker, pgdog = FakeDocker(), FakePgDog()

        reader = await ReadOnlyRole(docker, pgdog).ensure("db_1a2b3c4d", "usr_1a2b3c4d", "owner-secret")

        sql = "\n".join(command[-1] for _, command in docker.commands)
        assert reader.user == "ro_1a2b3c4d"
        assert "owner-secret" not in sql
        assert "default_transaction_read_only = on" in sql
        assert "NOSUPERUSER NOCREATEDB NOCREATEROLE" in sql
        assert "GRANT SELECT ON ALL TABLES" in sql
        assert "INSERT" not in sql
        assert "UPDATE" not in sql
        assert "ALL PRIVILEGES" not in sql
        for table in CASE_WITHHELD_TABLES:
            assert f"'{table}'" in sql
        assert pgdog.readers == [("db_1a2b3c4d", "ro_1a2b3c4d", reader.password, 3)]

    async def test_the_password_is_derived_so_nothing_new_is_stored(self) -> None:
        assert ReadOnlyRole.password_for("owner-secret") == ReadOnlyRole.password_for("owner-secret")
        assert ReadOnlyRole.password_for("owner-secret") != ReadOnlyRole.password_for("another")
        assert "owner-secret" not in ReadOnlyRole.password_for("owner-secret")

    async def test_a_name_that_is_not_an_identifier_never_reaches_sql(self) -> None:
        docker = FakeDocker()

        with pytest.raises(CaseDatabaseError):
            await ReadOnlyRole(docker, FakePgDog()).ensure("db; DROP DATABASE x", "usr_1", "pw")

        assert docker.commands == []


class TestCaseDirectory:
    def test_sequence_numbers_survive_a_new_directory_object(self, tmp_path: Path) -> None:
        CaseDirectory(tmp_path).next_seq()
        CaseDirectory(tmp_path).next_seq()

        assert CaseDirectory(tmp_path).next_seq() == 3

    def test_reveal_puts_back_only_what_this_case_masked(self, tmp_path: Path) -> None:
        (tmp_path / "mask.json").write_text(json.dumps({"«CLIENTE_1»": "Ferretería Lima SAC"}))

        texts = CaseDirectory(tmp_path).reveal(["«CLIENTE_1» debe 3 facturas, «CLIENTE_9» ninguna"])

        assert texts == ["Ferretería Lima SAC debe 3 facturas, «CLIENTE_9» ninguna"]

    def test_the_turn_is_readable_by_its_owner_only(self, tmp_path: Path) -> None:
        CaseDirectory(tmp_path).hand_over({"api_key": "sk"})

        assert (tmp_path / CASE_TURN_FILE).stat().st_mode & 0o777 == 0o600


class TestCaseManager:
    async def test_a_turn_relays_the_runner_numbered_and_removes_everything(self, tmp_path: Path) -> None:
        lines = [
            "Traceback (most recent call last):",
            json.dumps({"type": "tool_call", "tool": "company_profile", "arguments": {}}),
            json.dumps({"type": "text", "text": "Tienes contabilidad peruana."}),
            json.dumps({"type": "usage", "model": "claude-opus-5", "input_tokens": 900, "output_tokens": 120}),
            json.dumps({"type": "awaiting"}),
        ]
        docker, bus = FakeDocker(lines), FakeBus()
        cases = manager(tmp_path, docker, bus)

        assert await cases.turn(turn_args(), workspace()) == {"accepted": True}
        await finish(cases)

        events = bus.events()
        assert [event.type for event in events] == [
            CaseEventType.STARTED,
            CaseEventType.TOOL_CALL,
            CaseEventType.TEXT,
            CaseEventType.USAGE,
            CaseEventType.AWAITING,
        ]
        assert [event.seq for event in events] == [1, 2, 3, 4, 5]
        assert all(subject == f"ai.{AGENT}.case-1.evt" for subject, _ in bus.published)
        assert b"sk-ant-secret" not in b"".join(data for _, data in bus.published)
        assert docker.seen_turn is not None
        assert docker.seen_turn["api_key"] == "sk-ant-secret"
        assert docker.seen_turn["provider"] == "anthropic"
        assert docker.seen_turn["price"]["output"] == 25
        assert not (tmp_path / "case-1" / CASE_TURN_FILE).exists()
        assert docker.removed == ["runner-1"]
        assert docker.networks == []

    async def test_the_runner_gets_the_reader_and_never_the_owner(self, tmp_path: Path) -> None:
        docker = FakeDocker([json.dumps({"type": "awaiting"})])
        cases = manager(tmp_path, docker, FakeBus())

        await cases.turn(turn_args(), workspace())
        await finish(cases)

        started = docker.started[0]
        assert started["environment"]["PGUSER"] == "ro_1a2b3c4d"
        assert "owner-secret" not in json.dumps(started)
        assert started["volumes"] == {str(tmp_path / "case-1"): {"bind": "/case", "mode": "rw"}}

    async def test_a_runner_that_dies_without_answering_is_reported(self, tmp_path: Path) -> None:
        bus = FakeBus()
        cases = manager(tmp_path, FakeDocker([], exit_code=137), bus)

        await cases.turn(turn_args(), workspace())
        await finish(cases)

        assert bus.events()[-1].type == CaseEventType.ERROR
        assert "137" in bus.events()[-1].text

    async def test_the_second_question_waits_for_the_first_answer(self, tmp_path: Path) -> None:
        cases = manager(tmp_path, FakeDocker(hold=True), FakeBus())
        await cases.turn(turn_args(), workspace())

        with pytest.raises(CaseBusyError):
            await cases.turn(turn_args(), workspace())
        await cases.shutdown()

    async def test_stopping_removes_the_runner_and_says_why(self, tmp_path: Path) -> None:
        docker, bus = FakeDocker(hold=True), FakeBus()
        cases = manager(tmp_path, docker, bus)
        await cases.turn(turn_args(), workspace())
        for _ in range(50):
            if docker.started:
                break
            await asyncio.sleep(0.01)

        assert await cases.stop("case-1", "budget_exhausted") == {"stopped": True}
        await asyncio.gather(*cases.turns.values(), return_exceptions=True)

        assert bus.events()[-1] == CaseEvent(type=CaseEventType.STOPPED, seq=2, reason="budget_exhausted")
        assert docker.removed == ["runner-1"]

    async def test_a_case_id_that_could_escape_the_directory_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(CaseNotAllowedError):
            await manager(tmp_path, FakeDocker(), FakeBus()).turn(turn_args("../other"), workspace())

    async def test_reveal_answers_for_this_agents_cases_only(self, tmp_path: Path) -> None:
        cases = manager(tmp_path, FakeDocker(), FakeBus())
        (tmp_path / "case-1").mkdir()
        (tmp_path / "case-1" / "mask.json").write_text(json.dumps({"«EMAIL_1»": "ana@acme.pe"}))

        mine = RevealMessage(f"ai.{AGENT}.case-1.reveal", ["«EMAIL_1»"])
        theirs = RevealMessage("ai.agent-8.case-1.reveal", ["«EMAIL_1»"])
        await cases.on_reveal(mine)  # type: ignore[arg-type]
        await cases.on_reveal(theirs)  # type: ignore[arg-type]

        assert mine.answer == RevealResponse(texts=["ana@acme.pe"])
        assert theirs.answer is None

    async def test_recover_removes_left_runners_and_their_keys(self, tmp_path: Path) -> None:
        docker = FakeDocker()
        docker.leftovers = [("runner-old", {"dooservice.case": "case-9"})]
        docker.networks = ["case-case-9"]
        (tmp_path / "case-9").mkdir()
        (tmp_path / "case-9" / CASE_TURN_FILE).write_text("{}")

        await manager(tmp_path, docker, FakeBus()).recover()

        assert docker.removed == ["runner-old"]
        assert docker.networks == []
        assert not (tmp_path / "case-9" / CASE_TURN_FILE).exists()


class TestTurnHandler:
    def context(self, cases: CaseManager, state: RuntimeState, mode: EnvironmentMode) -> SimpleNamespace:
        environment = SimpleNamespace(
            id=uuid.uuid4(), name="acme", project_id=uuid.uuid4(), mode=mode, odoo_version="18.0",
            runtime_state=state,
            config=SimpleNamespace(
                pg_db_name="db_1a2b3c4d", pg_db_user="usr_1a2b3c4d", pg_db_password="owner-secret",
                pg_db_host="dooservice-pgdog", pg_db_port=6432,
            ),
        )

        async def get(_: uuid.UUID) -> SimpleNamespace:
            return environment

        async def get_by_id(_: uuid.UUID) -> SimpleNamespace:
            return SimpleNamespace(name="acme")

        sdk = SimpleNamespace(
            environments=SimpleNamespace(get=get), projects=SimpleNamespace(get_by_id=get_by_id),
        )
        return SimpleNamespace(args=msgspec.to_builtins(turn_args()), sdk=sdk, cases=cases)

    async def test_production_is_open_to_cases(self, tmp_path: Path) -> None:
        cases = manager(tmp_path, FakeDocker([json.dumps({"type": "awaiting"})]), FakeBus())

        result = await AiCaseTurn().run(self.context(cases, RuntimeState.RUNNING, EnvironmentMode.PRODUCTION))  # type: ignore[arg-type]
        await finish(cases)

        assert result == {"accepted": True}

    async def test_a_stopped_environment_is_refused(self, tmp_path: Path) -> None:
        cases = manager(tmp_path, FakeDocker(), FakeBus())

        with pytest.raises(EnvironmentNotRunningError):
            await AiCaseTurn().run(self.context(cases, RuntimeState.STOPPED, EnvironmentMode.DEVELOPMENT))  # type: ignore[arg-type]


class TestCompanyProfile:
    async def test_the_profile_is_read_by_the_runner_in_profile_mode_and_nothing_is_left(self, tmp_path: Path) -> None:
        profile = {"localization": ["l10n_pe"], "currencies": ["PEN"]}
        docker = FakeDocker(["arrancando", json.dumps({"type": "profile", "profile": profile})])
        docker.run_hardened = docker_without_turn(docker)  # type: ignore[method-assign]

        found = await manager(tmp_path, docker, FakeBus()).discover_profile(workspace())

        started = docker.started[0]
        assert found == profile
        assert started["environment"]["DOOSERVICE_RUNNER_MODE"] == "profile"
        assert started["environment"]["PGUSER"] == "ro_1a2b3c4d"
        assert started["volumes"] == {}
        assert docker.removed == ["runner-1"]
        assert docker.networks == []

    async def test_a_runner_that_prints_no_profile_is_an_error(self, tmp_path: Path) -> None:
        docker = FakeDocker([json.dumps({"type": "error", "text": "could not connect to the database"})])
        docker.run_hardened = docker_without_turn(docker)  # type: ignore[method-assign]

        with pytest.raises(ProfileNotReadError, match="could not connect"):
            await manager(tmp_path, docker, FakeBus()).discover_profile(workspace())

        assert docker.removed == ["runner-1"]

    async def test_the_handler_answers_with_the_profile(self, tmp_path: Path) -> None:
        docker = FakeDocker([json.dumps({"type": "profile", "profile": {"modules": 42}})])
        docker.run_hardened = docker_without_turn(docker)  # type: ignore[method-assign]
        cases = manager(tmp_path, docker, FakeBus())
        context = TestTurnHandler().context(cases, RuntimeState.RUNNING, EnvironmentMode.PRODUCTION)
        context.args = {"environment_id": str(uuid.uuid4())}

        assert await AiProfileDiscover().run(context) == {"profile": {"modules": 42}}  # type: ignore[arg-type]


def docker_without_turn(docker: FakeDocker):
    async def run_hardened(image: str, name: str, **options: Any) -> str:
        docker.started.append({"image": image, "name": name, **options})
        return "runner-1"

    return run_hardened
