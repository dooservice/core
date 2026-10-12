"""A console on production: only when the request means it, read only, with no repository,
the AI only when the organization allows it, and for half an hour at most."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import time
from types import SimpleNamespace

import pytest

from dooservice_models import EnvironmentMode, RuntimeState
from dooservice_sdk.console import ConsoleSession
from dooservice_sdk.console.control import ControlAction, ControlServer
from dooservice_sdk.console.production_access import ProductionAccess
from dooservice_sdk.console.sidecar import OperatorSidecar
from dooservice_sdk.errors import ConsoleNotAllowedError
from dooservice_sdk.jobs.handlers.console import ConsoleOpen

from .test_console_operator import workspace
from .test_console_session import open_context

PRODUCTION = SimpleNamespace(mode=EnvironmentMode.PRODUCTION, runtime_state=RuntimeState.RUNNING, container_id="odoo_1")


async def test_the_ai_on_production_needs_the_organization_to_allow_it() -> None:
    context = open_context(PRODUCTION, SimpleNamespace())
    context.args.update(production=True, tool="claude")

    with pytest.raises(ConsoleNotAllowedError, match="AI tools"):
        await ConsoleOpen().run(context)


def test_every_connection_on_production_opens_read_only(tmp_path: Path) -> None:
    sidecar = OperatorSidecar(None, "s1", tmp_path)  # type: ignore[arg-type]
    production = workspace(None)
    production.stage = "production"

    assert sidecar.environment(production)["PGOPTIONS"] == "-c default_transaction_read_only=on"
    assert "PGOPTIONS" not in sidecar.environment(workspace(None))


def test_a_production_session_is_shorter() -> None:
    def session(production: bool) -> ConsoleSession:
        return ConsoleSession("s1", "a", None, None, None, 80, 24, production=production)  # type: ignore[arg-type]

    assert (session(True).idle_seconds, session(True).max_seconds) == (600, 1800)
    assert session(False).max_seconds > 1800


class FakeReadRole:
    def __init__(self) -> None:
        self.dropped: list[str] = []

    async def create(self, session_id: str, database: str) -> tuple[str, str]:
        return "console_ro_s1", "read-password"

    async def drop(self, session_id: str, database: str) -> None:
        self.dropped.append(session_id)


async def test_the_container_knows_only_the_read_role_until_changes_are_allowed(tmp_path: Path) -> None:
    production = workspace(None)
    production.stage = "production"
    role = FakeReadRole()
    access = ProductionAccess(role, "s1", production)  # type: ignore[arg-type]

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
    access = ProductionAccess(FakeReadRole(), "s1", workspace(None))  # type: ignore[arg-type]

    access.allow(tmp_path, time.time() + 0.05)
    await asyncio.sleep(0.1)

    assert not (tmp_path / "write-credentials").exists()


async def test_what_a_production_session_runs_is_recorded(tmp_path: Path) -> None:
    kept: list[str] = []

    async def record(text: str) -> None:
        kept.append(text)

    control = ControlServer(tmp_path / "s.sock", "s1", workspace(None), None, None, record=record)  # type: ignore[arg-type]
    async for _ in control.perform(ControlAction.RECORD, {"text": "psql -c 'select 1'" + "x" * 3000}):
        pass

    assert kept[0].startswith("psql -c 'select 1'")
    assert len(kept[0]) == 2000
