"""A bridge opened onto one environment's database, or onto its test copy.

The spec is the environment's own: its image, its odoo.conf with the database credentials,
its addons mounted read only. Only the database name and the mode change: production is
only ever opened to read or to apply what was approved; the copy to test.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path
from typing import Any, Protocol

from dooservice_docker import DockerClient
from dooservice_models import Environment

from ..bridge import BridgeMode, BridgeSession, BridgeSpec
from ..bridge.materialize import BridgeRuntime
from ..environments.constants import ODOO_CONFIG_FILE
from ..platform.pins import ImagePins
from .constants import BRIDGE_RUNTIME_DIRNAME


class BridgeCalls(Protocol):
    async def call(self, verb: str, **args: Any) -> Any: ...


class BridgeOpener(Protocol):
    def open(
        self, environment: Environment, project_name: str, mode: BridgeMode, database: str = ""
    ) -> AbstractAsyncContextManager[BridgeCalls]: ...


class EnvironmentBridges:
    def __init__(self, docker: DockerClient, pins: ImagePins, projects_dir: Path, data_dir: Path) -> None:
        self.docker = docker
        self.pins = pins
        self.projects_dir = projects_dir
        self.data_dir = data_dir

    def spec(self, environment: Environment, project_name: str, mode: BridgeMode, database: str = "") -> BridgeSpec:
        root = self.projects_dir / project_name / environment.name
        addons = root / "addons"
        return BridgeSpec(
            image=self.pins.odoo(environment.odoo_version),
            database=database or environment.config.pg_db_name,
            config_dir=str(root / "config"),
            config_file=ODOO_CONFIG_FILE,
            mode=mode,
            addons_dir=str(addons) if addons.is_dir() else "",
            runtime_dir=BridgeRuntime.materialize(self.data_dir / BRIDGE_RUNTIME_DIRNAME),
            owner=f"business-{environment.id.hex[:12]}",
        )

    @asynccontextmanager
    async def open(
        self, environment: Environment, project_name: str, mode: BridgeMode, database: str = ""
    ) -> AsyncIterator[BridgeSession]:
        session = await BridgeSession.start(self.docker, self.spec(environment, project_name, mode, database))
        try:
            yield session
        finally:
            await session.close()
