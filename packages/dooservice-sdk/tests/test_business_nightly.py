"""Every production read once a night, in the maintenance window, never twice in one night,
and restarted first when its odoo.conf waits for the window."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
import uuid

from dooservice_transport.protocol.update_schedule import UpdateSchedule
import pytest

from dooservice_models import Environment, EnvironmentMode, Project
from dooservice_sdk.business import nightly as nightly_module
from dooservice_sdk.business.nightly import BusinessNightly
from dooservice_sdk.business.restarts import PendingRestart
from dooservice_sdk.business.service import BusinessService
from dooservice_sdk.platform.schedule import ScheduleFile

from .offline_docker import OfflineDocker

IN_WINDOW = datetime(2026, 10, 15, 3, 0, tzinfo=UTC)
OUT_OF_WINDOW = datetime(2026, 10, 15, 14, 0, tzinfo=UTC)


class CountingReading(BusinessService):
    def __init__(self, projects_dir: Path) -> None:
        super().__init__(OfflineDocker(), projects_dir)
        self.refreshed: list[tuple[str, str]] = []

    async def refresh(self, project_name: str, environment: Environment, reason: str) -> Any:
        self.refreshed.append((project_name, reason))
        return None


class Restarts:
    def __init__(self) -> None:
        self.restarted: list[str] = []

    async def live_container(self, environment: Environment) -> str:
        return "odoo-acme-production"

    async def restart_container(self, container: str) -> None:
        self.restarted.append(container)


class Server:
    def __init__(self, tmp_path: Path) -> None:
        self.restarts = Restarts()
        environments: Any = SimpleNamespace(live_container=self.restarts.live_container, docker=self.restarts)
        self.pending = PendingRestart(environments, tmp_path)
        self.nightly = BusinessNightly(CountingReading(tmp_path), tmp_path, self.pending)


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Server:
    project = Project(id=uuid.uuid4(), name="acme", has_repository=False, created_at=IN_WINDOW, updated_at=IN_WINDOW)
    environments = [
        Environment(id=uuid.uuid4(), name="production", project_id=project.id, mode=EnvironmentMode.PRODUCTION),
        Environment(id=uuid.uuid4(), name="dev", project_id=project.id, mode=EnvironmentMode.DEVELOPMENT),
    ]

    async def list_all() -> list[Environment]:
        return environments

    async def get_by_id(project_id: uuid.UUID) -> Project:
        return project

    monkeypatch.setattr(nightly_module.EnvironmentRepository, "list_all", staticmethod(list_all))
    monkeypatch.setattr(nightly_module.ProjectRepository, "get_by_id", staticmethod(get_by_id))
    ScheduleFile(tmp_path).write(UpdateSchedule(timezone="UTC"))
    return Server(tmp_path)


async def test_in_the_window_every_production_is_read(server: Server) -> None:
    assert await server.nightly.round(IN_WINDOW) == ["acme"]
    assert server.restarts.restarted == []


async def test_outside_the_window_nothing_is_read(server: Server) -> None:
    assert await server.nightly.round(OUT_OF_WINDOW) == []


async def test_a_night_is_read_once(server: Server) -> None:
    await server.nightly.round(IN_WINDOW)

    assert await server.nightly.round(IN_WINDOW) == []


async def test_a_production_marked_for_the_window_restarts_before_it_is_read(server: Server) -> None:
    server.pending.mark("acme")

    await server.nightly.round(IN_WINDOW)

    assert server.restarts.restarted == ["odoo-acme-production"]
    assert not server.pending.pending("acme")
