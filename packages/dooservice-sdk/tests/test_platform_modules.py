"""A new image's copy of the platform's modules is installed into the database that had an older one."""

from __future__ import annotations

import uuid

from dooservice_models import Environment, EnvironmentConfig, EnvironmentMode
from dooservice_models.container import ExecResult
from dooservice_sdk.platform.platform_modules import PlatformModules


class FakeDocker:
    def __init__(self, shipped: str, update_code: int = 0) -> None:
        self.shipped = shipped
        self.update_code = update_code
        self.ran: list[list[str]] = []
        self.restarted = 0

    async def run_command(self, container_id: str, command: list[str]) -> ExecResult:
        self.ran.append(command)
        if command[0] == "python3":
            return ExecResult(exit_code=0, output=self.shipped + "\n")
        return ExecResult(exit_code=self.update_code, output="")

    async def restart_container(self, container_id: str) -> None:
        self.restarted += 1


class FakePostgres:
    def __init__(self, installed: list[list[str]]) -> None:
        self.installed = installed

    async def rows(self, query: str, database: str = "postgres") -> list[list[str]]:
        return self.installed


def environment() -> Environment:
    return Environment(
        id=uuid.uuid4(),
        name="erp",
        project_id=uuid.uuid4(),
        mode=EnvironmentMode.PRODUCTION,
        config=EnvironmentConfig(pg_db_name="db_12345678"),
        container_id="odoo_erp",
    )


async def test_an_older_installed_module_is_updated_and_the_odoo_restarted() -> None:
    docker = FakeDocker("19.0.1.2.1")
    modules = PlatformModules(docker, FakePostgres([["dooservice_brain", "19.0.1.1.0"]]))

    updated = await modules.update(environment())

    assert updated == ["dooservice_brain"]
    assert docker.ran[-1][:5] == ["odoo", "-c", "/etc/odoo/odoo.conf", "-u", "dooservice_brain"]
    assert docker.restarted == 1


async def test_the_same_version_or_none_installed_changes_nothing() -> None:
    for installed in ([["dooservice_brain", "19.0.1.2.1"]], []):
        docker = FakeDocker("19.0.1.2.1")
        assert await PlatformModules(docker, FakePostgres(installed)).update(environment()) == []
        assert docker.restarted == 0
