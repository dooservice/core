"""A provision or clone that did not finish leaves nothing behind, and touches nothing else."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import cast
import uuid

import pytest

from dooservice_models import Environment, EnvironmentConfig, EnvironmentMode
from dooservice_sdk.environments import rollback as rollback_module
from dooservice_sdk.environments.rollback import EnvironmentRollback
from dooservice_sdk.environments.service import EnvironmentService


class Removals:
    def __init__(self, failing: str = "") -> None:
        self.done: list[str] = []
        self.failing = failing

    def step(self, name: str):
        async def run(*args, **kwargs) -> None:
            if name == self.failing:
                raise RuntimeError(name)
            self.done.append(f"{name} {' '.join(str(arg) for arg in args)}".strip())
        return run


def service(tmp_path: Path, removals: Removals) -> EnvironmentService:
    return cast("EnvironmentService", SimpleNamespace(
        docker=SimpleNamespace(remove_container=removals.step("container"), remove_volume=removals.step("volume")),
        pgdog=SimpleNamespace(remove_database=removals.step("pooler")),
        pg=SimpleNamespace(deprovision_environment=removals.step("database"), drop_role=removals.step("role")),
        former_case_role=lambda owner: f"case_{owner}",
        projects_dir=tmp_path,
    ))


@pytest.fixture
def environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Environment:
    project = SimpleNamespace(name="shop")

    async def get_by_id(project_id: uuid.UUID) -> SimpleNamespace:
        return project

    monkeypatch.setattr(rollback_module.ProjectRepository, "get_by_id", staticmethod(get_by_id))
    created = Environment(
        id=uuid.UUID("ee2977b8-5e5d-452d-bd3b-189ef92fb81f"), name="shop-development-ee29", project_id=uuid.uuid4(),
        mode=EnvironmentMode.DEVELOPMENT, config=EnvironmentConfig(pg_db_name="db_ee2977b8", pg_db_user="usr_ee2977b8"),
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
        "role case_usr_ee2977b8",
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
