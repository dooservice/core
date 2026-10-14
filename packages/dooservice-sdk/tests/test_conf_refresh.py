"""An environment's odoo.conf is brought up to date when the agent starts."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
import uuid

import pytest

from dooservice_models import Environment, EnvironmentConfig, EnvironmentMode
from dooservice_sdk.bootstrap import PgDogConfig, PostgresProvisioning
from dooservice_sdk.environments import conf_refresh
from dooservice_sdk.environments.conf_refresh import ConfRefresh
from dooservice_sdk.environments.odoo_conf import OdooConf
from dooservice_sdk.environments.service import EnvironmentService

from .offline_docker import OfflineDocker


def environment(mode: EnvironmentMode) -> Environment:
    return Environment(
        id=uuid.uuid4(),
        name=f"shop-{mode.value}",
        project_id=uuid.uuid4(),
        mode=mode,
        config=EnvironmentConfig(pg_db_name="db_shop", pg_db_user="usr_shop"),
    )


class RestartingDocker(OfflineDocker):
    def __init__(self) -> None:
        super().__init__()
        self.restarted: list[str] = []

    async def restart_container(self, container_id: str, timeout: int = 10) -> None:
        self.restarted.append(container_id)


class Environments(EnvironmentService):
    async def live_container(self, environment: Environment) -> str:
        return f"odoo_{environment.id.hex}"


@dataclass
class Server:
    service: Environments
    restarted: list[str]
    root: Path


@pytest.fixture
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Server:
    async def get_by_id(project_id: uuid.UUID) -> SimpleNamespace:
        return SimpleNamespace(name="shop")

    monkeypatch.setattr(conf_refresh.ProjectRepository, "get_by_id", staticmethod(get_by_id))
    docker = RestartingDocker()
    service = Environments(docker, PgDogConfig(docker, tmp_path / "pgdog"), PostgresProvisioning(docker), tmp_path)
    return Server(service=service, restarted=docker.restarted, root=tmp_path / "shop")


def stale_conf(server: Server, env: Environment) -> Path:
    path = server.root / env.name / "config" / "odoo.conf"
    path.parent.mkdir(parents=True)
    path.write_text("[options]\ndb_name = db_shop\ndbfilter = ^db_shop$\n")
    return path


async def test_a_stale_development_conf_is_written_and_its_odoo_restarted(server: Server) -> None:
    env = environment(EnvironmentMode.DEVELOPMENT)
    path = stale_conf(server, env)

    assert await ConfRefresh(server.service, 10).refresh(env)
    assert "dbfilter" not in path.read_text()
    assert server.restarted == [f"odoo_{env.id.hex}"]


async def test_production_takes_the_new_conf_without_a_restart(server: Server) -> None:
    env = environment(EnvironmentMode.PRODUCTION)
    path = stale_conf(server, env)

    assert await ConfRefresh(server.service, 10).refresh(env)
    assert "dbfilter" not in path.read_text()
    assert server.restarted == []


async def test_a_conf_already_current_is_left_alone(server: Server) -> None:
    env = environment(EnvironmentMode.DEVELOPMENT)
    path = stale_conf(server, env)
    path.write_text(OdooConf.render(env, [], 10))

    assert not await ConfRefresh(server.service, 10).refresh(env)
    assert server.restarted == []
