"""The platform's key for Connect reaches every environment's odoo.conf and stays there.

Written with the server-wide module beside it, kept by every rewrite of the file, and
left alone where it is already: Odoo reads it at its next start, nothing is restarted.
"""

from __future__ import annotations

import configparser
from pathlib import Path
from types import SimpleNamespace
import uuid

import pytest

from dooservice_models.environment import Environment, EnvironmentConfig, EnvironmentMode
from dooservice_sdk.connect import ConnectConfiguration, configuration as configuration_module
from dooservice_sdk.environments.odoo_conf import OdooConf

KEY = "q3Vx0n7cZK2pX9tY8wLbV1mR4sJfH6dG0aEuCiOkNlU="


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
    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.environment = production()
        self.conf = tmp_path / "acme" / "production" / "config" / "odoo.conf"
        OdooConf.write(self.conf, self.environment, ["/mnt/addons"])

        async def environments() -> list:
            return [self.environment]

        async def project(_project_id: object) -> SimpleNamespace:
            return SimpleNamespace(name="acme")

        monkeypatch.setattr(configuration_module.EnvironmentRepository, "list_all", staticmethod(environments))
        monkeypatch.setattr(configuration_module.ProjectRepository, "get_by_id", staticmethod(project))
        self.configuration = ConnectConfiguration(tmp_path)


async def test_the_key_and_the_server_wide_module_are_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    server = Server(tmp_path, monkeypatch)

    assert await server.configuration.write_all(KEY) == 1

    written = options(server.conf)
    assert written["dooservice_connect_key"] == KEY
    assert written["server_wide_modules"] == "base,web,dooservice_connect"
    assert written["db_name"] == "acme"


async def test_every_rewrite_of_odoo_conf_keeps_them(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    server = Server(tmp_path, monkeypatch)
    await server.configuration.write_all(KEY)

    OdooConf.write(server.conf, server.environment, ["/mnt/addons"])

    assert options(server.conf)["dooservice_connect_key"] == KEY
    assert options(server.conf)["server_wide_modules"] == "base,web,dooservice_connect"


async def test_a_file_that_has_them_is_left_alone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    server = Server(tmp_path, monkeypatch)
    await server.configuration.write_all(KEY)

    assert await server.configuration.write_all(KEY) == 0


async def test_a_new_environment_takes_the_key_it_was_given_last(tmp_path: Path) -> None:
    projects = tmp_path / "projects"
    ConnectConfiguration(projects).remember(KEY)
    conf = projects / "acme" / "development-1a2b" / "config" / "odoo.conf"

    OdooConf.write(conf, production(), [])

    assert options(conf)["dooservice_connect_key"] == KEY
    assert options(conf)["server_wide_modules"] == "base,web,dooservice_connect"
