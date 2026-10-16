"""The assistant's key goes into production's odoo.conf, survives every rewrite, and leaves when emptied.

Odoo reads the file only when it starts, so production restarts for it only when that
was asked for; otherwise the next deploy picks it up.
"""

from __future__ import annotations

import configparser
from pathlib import Path
from types import SimpleNamespace
from typing import Any
import uuid

from dooservice_models.environment import Environment, EnvironmentConfig, EnvironmentMode
from dooservice_sdk.business.configuration import BusinessConfiguration
from dooservice_sdk.environments.odoo_conf import OdooConf

KEY = "dsa_project-key-that-opens-one-project"
URL = "https://api.dooservice.sh/api/v2"


class Restarts:
    def __init__(self) -> None:
        self.restarted: list[str] = []

    async def live_container(self, environment: Environment) -> str:
        return "odoo-acme-production"

    async def restart_container(self, container: str) -> None:
        self.restarted.append(container)


def production() -> Environment:
    config = EnvironmentConfig(pg_db_name="acme", pg_db_user="acme", pg_db_password="secret")
    return Environment(
        id=uuid.uuid4(),
        name="production",
        project_id=uuid.uuid4(),
        mode=EnvironmentMode.PRODUCTION,
        odoo_version="19.0",
        config=config,
    )


def options(path: Path) -> dict[str, str]:
    parsed = configparser.ConfigParser(interpolation=None)
    parsed.read(path)
    return dict(parsed["options"])


class Server:
    def __init__(self, tmp_path: Path) -> None:
        self.environment = production()
        self.conf = tmp_path / "acme" / "production" / "config" / "odoo.conf"
        OdooConf.write(self.conf, self.environment, ["/mnt/addons"])
        self.restarts = Restarts()
        environments: Any = SimpleNamespace(live_container=self.restarts.live_container, docker=self.restarts)
        self.configuration = BusinessConfiguration(environments, tmp_path)

    async def write(self, key: str = KEY, restart: bool = False) -> dict:
        return await self.configuration.write("acme", self.environment, key, URL, restart)


async def test_the_key_and_address_are_written_and_nothing_else_moves(tmp_path: Path) -> None:
    server = Server(tmp_path)
    before = options(server.conf)

    answer = await server.write()

    written = options(server.conf)
    assert answer == {"written": True, "restarted": False}
    assert (written["dooservice_assistant_key"], written["dooservice_assistant_url"]) == (KEY, URL)
    assert {name: value for name, value in written.items() if not name.startswith("dooservice_")} == before
    assert server.restarts.restarted == []


async def test_every_rewrite_of_odoo_conf_keeps_them(tmp_path: Path) -> None:
    server = Server(tmp_path)
    await server.write()

    OdooConf.write(server.conf, server.environment, ["/mnt/addons"])

    assert options(server.conf)["dooservice_assistant_key"] == KEY
    wanted = OdooConf.render(server.environment, ["/mnt/addons"], 0, OdooConf.kept(server.conf))
    assert wanted == server.conf.read_text(), "a refresh finds nothing to change"


async def test_an_empty_key_takes_both_out(tmp_path: Path) -> None:
    server = Server(tmp_path)
    await server.write()

    await server.write(key="")

    assert not [name for name in options(server.conf) if name.startswith("dooservice_assistant")]


async def test_production_restarts_only_when_asked_now(tmp_path: Path) -> None:
    server = Server(tmp_path)

    answer = await server.write(restart=True)

    assert answer["restarted"] is True
    assert server.restarts.restarted == ["odoo-acme-production"]


def test_the_platform_addons_come_last() -> None:
    parsed = configparser.ConfigParser(interpolation=None)
    parsed.read_string(OdooConf.render(production(), ["/mnt/addons"]))

    assert parsed["options"]["addons_path"].split(",")[-2:] == ["/mnt/addons", "/opt/dooservice/addons"]
