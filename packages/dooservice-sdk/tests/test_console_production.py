"""A console on production: only when the request means it, read only, with no repository,
the AI only when the organization allows it, and for half an hour at most."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from dooservice_models import EnvironmentMode, RuntimeState
from dooservice_sdk.console import ConsoleSession
from dooservice_sdk.console.control import ControlAction, ControlServer
from dooservice_sdk.console.sidecar import OperatorSidecar
from dooservice_sdk.console.target import OperatorTarget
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


def test_changes_are_allowed_until_a_moment_written_whole(tmp_path: Path) -> None:
    target = OperatorTarget(None, "s1", None, workspace(None), None, tmp_path, None, None)  # type: ignore[arg-type]

    target.allow_changes(1_900_000_000)

    assert (tmp_path / "changes-until").read_text() == "1900000000\n"
    assert not (tmp_path / "changes-until.partial").exists()
    assert oct((tmp_path / "changes-until").stat().st_mode)[-3:] == "644"


async def test_what_a_production_session_runs_is_recorded(tmp_path: Path) -> None:
    kept: list[str] = []

    async def record(text: str) -> None:
        kept.append(text)

    control = ControlServer(tmp_path / "s.sock", "s1", workspace(None), None, None, record=record)  # type: ignore[arg-type]
    async for _ in control.perform(ControlAction.RECORD, {"text": "psql -c 'select 1'" + "x" * 3000}):
        pass

    assert kept[0].startswith("psql -c 'select 1'")
    assert len(kept[0]) == 2000
