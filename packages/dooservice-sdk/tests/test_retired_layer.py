"""What the business layer left goes as an environment takes a new image, and only once."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import uuid

from dooservice_models.container import ExecResult
from dooservice_models.environment import Environment, EnvironmentConfig, EnvironmentMode
from dooservice_sdk.platform.retired_layer import RetiredBusinessLayer


class Docker:
    def __init__(self, exit_code: int = 0) -> None:
        self.commands: list[list[str]] = []
        self.restarted: list[str] = []
        self.exit_code = exit_code

    async def run_command(self, container_id: str, command: list[str]) -> ExecResult:
        self.commands.append(command)
        return ExecResult(exit_code=self.exit_code, output="")

    async def restart_container(self, container_id: str) -> None:
        self.restarted.append(container_id)


class Postgres:
    def __init__(self, installed: bool, role: bool) -> None:
        self.installed = installed
        self.role = role
        self.queries: list[tuple[str, str]] = []
        self.dropped: list[str] = []

    async def rows(self, query: str, database: str = "postgres") -> list[list[str]]:
        self.queries.append((query, database))
        if "ir_module_module" in query:
            return [["1"]] if self.installed else []
        if "pg_roles" in query:
            return [["1"]] if self.role else []
        return []

    async def drop_database(self, database: str) -> None:
        self.dropped.append(database)


def environment() -> Environment:
    config = EnvironmentConfig(pg_db_name="db_contoso", pg_db_user="usr_contoso", pg_db_password="x")
    return Environment(
        id=uuid.uuid4(),
        name="production",
        project_id=uuid.uuid4(),
        mode=EnvironmentMode.PRODUCTION,
        odoo_version="19.0",
        config=config,
        container_id="odoo_contoso",
    )


async def clear(docker: Docker, pg: Postgres, projects_dir: Path) -> str:
    project = SimpleNamespace(name="contoso")
    target = environment()
    with patch("dooservice_sdk.platform.retired_layer.ProjectRepository.get_by_id", AsyncMock(return_value=project)):
        await RetiredBusinessLayer(docker, pg, projects_dir).clear(target)
    return target.container()


async def test_an_installed_module_is_uninstalled_and_everything_left_goes(tmp_path: Path) -> None:
    for folder in ("business", "brain"):
        (tmp_path / "contoso" / folder).mkdir(parents=True)
    docker, pg = Docker(), Postgres(installed=True, role=True)

    container = await clear(docker, pg, tmp_path)

    shell = docker.commands[0][-1]
    assert "odoo shell" in shell
    assert "button_immediate_uninstall" in shell
    assert docker.restarted == [container]
    assert ("DROP OWNED BY dooservice_brain_reader", "db_contoso") in pg.queries
    assert pg.dropped == ["db_contoso_test"]
    assert not (tmp_path / "contoso" / "business").exists()
    assert not (tmp_path / "contoso" / "brain").exists()


async def test_a_clean_environment_is_left_alone(tmp_path: Path) -> None:
    docker, pg = Docker(), Postgres(installed=False, role=False)

    await clear(docker, pg, tmp_path)

    assert docker.commands == []
    assert docker.restarted == []
    assert not any("DROP OWNED" in query for query, _ in pg.queries)


async def test_a_failed_uninstall_does_not_restart_the_odoo(tmp_path: Path) -> None:
    docker, pg = Docker(exit_code=1), Postgres(installed=True, role=False)

    await clear(docker, pg, tmp_path)

    assert docker.restarted == []
