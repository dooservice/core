"""business.configure: the sealed key into odoo.conf, production restarted now or marked for the window."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from dooservice_models import Environment
from dooservice_protocol import ApplyWhen, ConfigureArgs
from dooservice_sdk.business.configuration import BusinessConfiguration
from dooservice_sdk.business.configuring import BusinessConfiguring
from dooservice_sdk.business.restarts import PendingRestart
from dooservice_sdk.business.service import BusinessService
from dooservice_sdk.environments.odoo_conf import OdooConf

from .business_provider import SealedKeys
from .offline_docker import OfflineDocker
from .test_business_configure import KEY, URL, Restarts, options, production


class LocatedService(BusinessService):
    def __init__(self, tmp_path: Path, environment: Environment) -> None:
        super().__init__(OfflineDocker(), tmp_path)
        self.environment = environment

    async def located(self, environment_id: str) -> tuple[Environment, str]:  # type: ignore[override]
        return self.environment, "acme"


class Server:
    def __init__(self, tmp_path: Path) -> None:
        self.environment = production()
        OdooConf.write(tmp_path / "acme" / "production" / "config" / "odoo.conf", self.environment, ["/mnt/addons"])
        self.restarts = Restarts()
        environments: Any = SimpleNamespace(live_container=self.restarts.live_container, docker=self.restarts)
        self.pending = PendingRestart(environments, tmp_path)
        self.keys = SealedKeys(tmp_path)
        self.configuring = BusinessConfiguring(
            LocatedService(tmp_path, self.environment),
            BusinessConfiguration(environments, tmp_path),
            self.pending,
            self.keys.sealing,
        )
        self.conf = tmp_path / "acme" / "production" / "config" / "odoo.conf"

    def sealed(self) -> str:
        return self.keys.account().sealed_key


async def test_asked_for_now_the_key_is_written_and_production_restarts(tmp_path: Path) -> None:
    server = Server(tmp_path)

    result = await server.configuring.run(ConfigureArgs("e", URL, server.sealed(), ApplyWhen.NOW))

    assert (result.written, result.restarted, result.restart_pending) == (True, True, False)
    assert options(server.conf)["dooservice_assistant_key"] == server.keys.sealing.open(server.sealed())
    assert options(server.conf)["dooservice_assistant_url"] == URL
    assert server.restarts.restarted == ["odoo-acme-production"]
    assert not server.pending.pending("acme")


async def test_asked_for_the_window_production_is_marked_and_not_restarted(tmp_path: Path) -> None:
    server = Server(tmp_path)

    result = await server.configuring.run(ConfigureArgs("e", URL, server.sealed(), ApplyWhen.WINDOW))

    assert (result.written, result.restarted, result.restart_pending) == (True, False, True)
    assert server.restarts.restarted == []
    assert server.pending.pending("acme")


async def test_an_empty_key_takes_the_options_out(tmp_path: Path) -> None:
    server = Server(tmp_path)
    await server.configuring.run(ConfigureArgs("e", URL, server.sealed(), ApplyWhen.NOW))

    result = await server.configuring.run(ConfigureArgs("e", "", "", ApplyWhen.NOW))

    assert result.written is True
    assert not [name for name in options(server.conf) if name.startswith("dooservice_assistant")]
    assert KEY not in server.conf.read_text()
