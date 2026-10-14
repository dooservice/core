"""A provision or clone that did not finish leaves nothing behind, and touches nothing else."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import uuid

import pytest

from dooservice_models import Environment, EnvironmentConfig, EnvironmentMode
from dooservice_models.constants import CASE_READ_ONLY_ROLE_PREFIX
from dooservice_sdk.bootstrap import PgDogConfig, PostgresProvisioning
from dooservice_sdk.environments import rollback as rollback_module
from dooservice_sdk.environments.rollback import EnvironmentRollback
from dooservice_sdk.environments.service import EnvironmentService

from .offline_docker import OfflineDocker


class Removals:
    def __init__(self, failing: str = "") -> None:
        self.done: list[str] = []
        self.failing = failing

    async def record(self, step: str, *names: str) -> None:
        if step == self.failing:
            raise RuntimeError(step)
        self.done.append(" ".join((step, *names)))


class RemovingDocker(OfflineDocker):
    def __init__(self, removals: Removals) -> None:
        super().__init__()
        self.removals = removals

    async def remove_container(self, container_id: str, force: bool = False, volumes: bool = True) -> None:
        await self.removals.record("container", container_id)

    async def remove_volume(self, name: str) -> None:
        await self.removals.record("volume", name)


class RemovingPooler(PgDogConfig):
    def __init__(self, docker: RemovingDocker, config_dir: Path) -> None:
        super().__init__(docker, config_dir)
        self.removals = docker.removals

    async def remove_database(self, database: str, user: str) -> None:
        await self.removals.record("pooler", database, user)


class RemovingPostgres(PostgresProvisioning):
    def __init__(self, docker: RemovingDocker) -> None:
        super().__init__(docker)
        self.removals = docker.removals

    async def deprovision_environment(self, database: str, role: str) -> None:
        await self.removals.record("database", database, role)

    async def drop_role(self, role: str) -> None:
        await self.removals.record("role", role)


def service(tmp_path: Path, removals: Removals) -> EnvironmentService:
    docker = RemovingDocker(removals)
    return EnvironmentService(docker, RemovingPooler(docker, tmp_path / "pgdog"), RemovingPostgres(docker), tmp_path)


@pytest.fixture
def environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Environment:
    project = SimpleNamespace(name="shop")

    async def get_by_id(project_id: uuid.UUID) -> SimpleNamespace:
        return project

    monkeypatch.setattr(rollback_module.ProjectRepository, "get_by_id", staticmethod(get_by_id))
    created = Environment(
        id=uuid.UUID("ee2977b8-5e5d-452d-bd3b-189ef92fb81f"),
        name="shop-development-ee29",
        project_id=uuid.uuid4(),
        mode=EnvironmentMode.DEVELOPMENT,
        config=EnvironmentConfig(pg_db_name="db_ee2977b8", pg_db_user="usr_ee2977b8"),
    )
    (tmp_path / "shop" / created.name / "config").mkdir(parents=True)
    return created


def names_taken(monkeypatch: pytest.MonkeyPatch, taken: bool) -> None:
    async def exists_with_name(project_id: uuid.UUID, name: str) -> bool:
        return taken

    monkeypatch.setattr(rollback_module.EnvironmentRepository, "exists_with_name", staticmethod(exists_with_name))


async def test_everything_named_after_the_environment_goes(
    tmp_path: Path, environment: Environment, monkeypatch: pytest.MonkeyPatch
) -> None:
    names_taken(monkeypatch, False)
    removals = Removals()
    leftover = tmp_path / "clone_1234.zip"
    leftover.write_text("dump")
    failed = await EnvironmentRollback(service(tmp_path, removals)).undo(environment, [str(leftover)])
    assert failed == []
    assert removals.done == [
        "container odoo_ee2977b85e5d452dbd3b189ef92fb81f",
        "volume odoo_data_ee2977b85e5d452dbd3b189ef92fb81f",
        "pooler db_ee2977b8 usr_ee2977b8",
        "database db_ee2977b8 usr_ee2977b8",
        f"role {CASE_READ_ONLY_ROLE_PREFIX}ee2977b8",
    ]
    assert not (tmp_path / "shop" / environment.name).exists()
    assert not leftover.exists()


async def test_one_step_failing_does_not_stop_the_rest(
    tmp_path: Path, environment: Environment, monkeypatch: pytest.MonkeyPatch
) -> None:
    names_taken(monkeypatch, False)
    removals = Removals(failing="pooler")
    failed = await EnvironmentRollback(service(tmp_path, removals)).undo(environment)
    assert failed == ["pooler"]
    assert len(removals.done) == 4
    assert not (tmp_path / "shop" / environment.name).exists()


async def test_a_folder_a_saved_environment_answers_to_stays(
    tmp_path: Path, environment: Environment, monkeypatch: pytest.MonkeyPatch
) -> None:
    names_taken(monkeypatch, True)
    await EnvironmentRollback(service(tmp_path, Removals())).undo(environment)
    assert (tmp_path / "shop" / environment.name / "config").exists()
