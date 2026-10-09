"""An environment's odoo.conf is brought up to date when the agent starts."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import cast
import uuid

import pytest

from dooservice_models import Environment, EnvironmentConfig, EnvironmentMode
from dooservice_sdk.environments import conf_refresh, odoo_conf
from dooservice_sdk.environments.conf_refresh import ConfRefresh
from dooservice_sdk.environments.service import EnvironmentService


def environment(mode: EnvironmentMode) -> Environment:
    return Environment(
        id=uuid.uuid4(), name=f"shop-{mode.value}", project_id=uuid.uuid4(), mode=mode,
        config=EnvironmentConfig(pg_db_name="db_shop", pg_db_user="usr_shop"),
    )


@pytest.fixture
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    async def get_by_id(project_id: uuid.UUID) -> SimpleNamespace:
        return SimpleNamespace(name="shop")

    restarted: list[str] = []

    async def restart_container(container: str) -> None:
        restarted.append(container)

    async def live_container(environment: Environment) -> str:
        return f"odoo_{environment.id.hex}"

    monkeypatch.setattr(conf_refresh.ProjectRepository, "get_by_id", staticmethod(get_by_id))
    docker = SimpleNamespace(restart_container=restart_container)
    service = SimpleNamespace(projects_dir=tmp_path, live_container=live_container, docker=docker)
    return SimpleNamespace(service=cast("EnvironmentService", service), restarted=restarted, root=tmp_path / "shop")


def stale_conf(server: SimpleNamespace, env: Environment) -> Path:
    path = server.root / env.name / "config" / "odoo.conf"
    path.parent.mkdir(parents=True)
    path.write_text("[options]\ndb_name = db_shop\ndbfilter = ^db_shop$\n")
    return path


async def test_a_stale_development_conf_is_written_and_its_odoo_restarted(server: SimpleNamespace) -> None:
    env = environment(EnvironmentMode.DEVELOPMENT)
    path = stale_conf(server, env)

    assert await ConfRefresh(server.service, 10).refresh(env)
    assert "dbfilter" not in path.read_text()
    assert server.restarted == [f"odoo_{env.id.hex}"]


async def test_production_takes_the_new_conf_without_a_restart(server: SimpleNamespace) -> None:
    env = environment(EnvironmentMode.PRODUCTION)
    path = stale_conf(server, env)

    assert await ConfRefresh(server.service, 10).refresh(env)
    assert "dbfilter" not in path.read_text()
    assert server.restarted == []


async def test_a_conf_already_current_is_left_alone(server: SimpleNamespace) -> None:
    env = environment(EnvironmentMode.DEVELOPMENT)
    path = stale_conf(server, env)
    path.write_text(odoo_conf.render(env, [], 10))

    assert not await ConfRefresh(server.service, 10).refresh(env)
    assert server.restarted == []
