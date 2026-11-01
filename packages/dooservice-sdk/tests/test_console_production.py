"""A console on production: only when the request means it, read only, with no repository,
the AI only when the organization allows it, and for half an hour at most."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import time

import pytest

from dooservice_models import EnvironmentMode, EnvironmentState
from dooservice_sdk.bootstrap import PgDogConfig, PostgresProvisioning
from dooservice_sdk.console import ConsoleSession
from dooservice_sdk.console.control import ControlAction, ControlServer
from dooservice_sdk.console.holds import EnvironmentHolds
from dooservice_sdk.console.production_access import ProductionAccess
from dooservice_sdk.console.read_role import ConsoleReadRole
from dooservice_sdk.console.sidecar import OperatorSidecar
from dooservice_sdk.errors import ConsoleNotAllowedError
from dooservice_sdk.jobs.handlers.console import ConsoleOpen

from .offline_docker import OfflineDocker
from .test_console_operator import workspace
from .test_console_session import FakeBus, FakeTarget, an_environment, open_context


async def test_the_ai_on_production_needs_the_organization_to_allow_it(tmp_path: Path) -> None:
    context = open_context(an_environment(EnvironmentMode.PRODUCTION, EnvironmentState.RUNNING), tmp_path)
    context.args.update(production=True, tool="claude")

    with pytest.raises(ConsoleNotAllowedError, match="AI tools"):
        await ConsoleOpen().run(context)


def test_every_connection_on_production_opens_read_only(tmp_path: Path) -> None:
    sidecar = OperatorSidecar(OfflineDocker(), "s1", tmp_path)
    production = workspace(None)
    production.stage = "production"

    assert sidecar.environment(production)["PGOPTIONS"] == "-c default_transaction_read_only=on"
    assert "PGOPTIONS" not in sidecar.environment(workspace(None))


def test_a_production_session_is_shorter() -> None:
    def session(production: bool) -> ConsoleSession:
        return ConsoleSession("s1", "a", FakeBus(), OfflineDocker(), FakeTarget(), 80, 24, production=production)

    assert (session(True).idle_seconds, session(True).max_seconds) == (600, 1800)
    assert session(False).max_seconds > 1800


class FakeReadRole(ConsoleReadRole):
    def __init__(self) -> None:
        docker = OfflineDocker()
        super().__init__(PostgresProvisioning(docker), PgDogConfig(docker, Path("pgdog")))
        self.dropped: list[str] = []

    async def create(self, session_id: str, database: str) -> tuple[str, str]:
        return "console_ro_s1", "read-password"

    async def drop(self, session_id: str, database: str) -> None:
        self.dropped.append(session_id)


async def test_the_container_knows_only_the_read_role_until_changes_are_allowed(tmp_path: Path) -> None:
    production = workspace(None)
    production.stage = "production"
    role = FakeReadRole()
    access = ProductionAccess(role, "s1", production)

    await access.open()
    assert (production.database_user, production.database_password) == ("console_ro_s1", "read-password")
    assert not (tmp_path / "write-credentials").exists()

    access.allow(tmp_path, time.time() + 600)
    credentials = json.loads((tmp_path / "write-credentials").read_text())
    assert (credentials["user"], credentials["password"]) == ("u", "p")
    assert oct((tmp_path / "write-credentials").stat().st_mode)[-3:] == "600"

    access.allow(tmp_path, 0)
    assert not (tmp_path / "write-credentials").exists()
    assert not (tmp_path / "changes-until").exists()

    await access.close(tmp_path)
    assert role.dropped == ["s1"]


async def test_the_write_credentials_go_by_themselves_when_the_time_is_up(tmp_path: Path) -> None:
    access = ProductionAccess(FakeReadRole(), "s1", workspace(None))

    access.allow(tmp_path, time.time() + 0.05)
    await asyncio.sleep(0.1)

    assert not (tmp_path / "write-credentials").exists()


async def test_what_a_production_session_runs_is_recorded(tmp_path: Path) -> None:
    kept: list[str] = []

    async def record(text: str) -> None:
        kept.append(text)

    control = ControlServer(
        tmp_path / "s.sock", "s1", workspace(None), OfflineDocker(), EnvironmentHolds(), record=record
    )
    async for _ in control.perform(ControlAction.RECORD, {"text": "psql -c 'select 1'" + "x" * 3000}):
        pass

    assert kept[0].startswith("psql -c 'select 1'")
    assert len(kept[0]) == 2000
