"""The brains read once a night, in the maintenance window, and never twice in one night."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
import uuid

from dooservice_transport.protocol.update_schedule import UpdateSchedule
import pytest

from dooservice_models import Environment, EnvironmentMode, Project
from dooservice_sdk.brain import nightly as nightly_module
from dooservice_sdk.brain.nightly import BrainNightly
from dooservice_sdk.brain.service import BrainService
from dooservice_sdk.platform.schedule import ScheduleFile

from .offline_docker import OfflineDocker

IN_WINDOW = datetime(2026, 10, 15, 3, 0, tzinfo=UTC)
OUT_OF_WINDOW = datetime(2026, 10, 15, 14, 0, tzinfo=UTC)


class CountingBrain(BrainService):
    def __init__(self, projects_dir: Path) -> None:
        super().__init__(OfflineDocker(), projects_dir)
        self.refreshed: list[tuple[str, str]] = []

    async def refresh(self, project_name: str, reason: str) -> dict:
        self.refreshed.append((project_name, reason))
        return {}


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> BrainNightly:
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
    return BrainNightly(CountingBrain(tmp_path), tmp_path)


async def test_in_the_window_every_production_is_read(server: BrainNightly) -> None:
    assert await server.round(IN_WINDOW) == ["acme"]


async def test_outside_the_window_nothing_is_read(server: BrainNightly) -> None:
    assert await server.round(OUT_OF_WINDOW) == []


async def test_a_night_is_read_once(server: BrainNightly) -> None:
    await server.round(IN_WINDOW)

    assert await server.round(IN_WINDOW) == []
