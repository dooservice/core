"""The platform's own modules brought up to the version a new image carries.

An image ships `dooservice_brain` and its siblings; a database that installed an older
version keeps reading fields the new code defines and its tables lack, until the module is
updated. So when an environment takes a new image, each of them that is installed and
older than the image's copy is updated, and the Odoo restarted on it.
"""

from __future__ import annotations

import logging
from typing import Protocol

from dooservice_models import Environment
from dooservice_models.container import ExecResult

from ..environments.constants import ODOO_CONFIG_FILE, PLATFORM_ADDONS
from .constants import PLATFORM_MODULES

log = logging.getLogger(__name__)

INSTALLED = "SELECT name, latest_version FROM ir_module_module WHERE state = 'installed' AND name IN ({names})"
MANIFEST_VERSION = "import ast, sys; print(ast.literal_eval(open(sys.argv[1]).read())['version'])"


class Containers(Protocol):
    async def run_command(self, container_id: str, command: list[str]) -> ExecResult: ...
    async def restart_container(self, container_id: str) -> None: ...


class Rows(Protocol):
    async def rows(self, query: str, database: str = "postgres") -> list[list[str]]: ...


class PlatformModules:
    def __init__(self, docker: Containers, pg: Rows) -> None:
        self.docker = docker
        self.pg = pg

    async def outdated(self, environment: Environment) -> list[str]:
        names = ", ".join(f"'{name}'" for name in PLATFORM_MODULES)
        installed = await self.pg.rows(INSTALLED.format(names=names), environment.config.pg_db_name)
        outdated = []
        for name, version in (row for row in installed if len(row) == 2):
            manifest = f"{PLATFORM_ADDONS}/{name}/__manifest__.py"
            shipped = await self.docker.run_command(
                environment.container(), ["python3", "-c", MANIFEST_VERSION, manifest]
            )
            if shipped.exit_code == 0 and shipped.output.strip() not in ("", version):
                outdated.append(name)
        return outdated

    async def update(self, environment: Environment) -> list[str]:
        """Which were updated; an update that fails is logged and leaves the Odoo as it is."""
        try:
            outdated = await self.outdated(environment)
        except RuntimeError:
            log.warning("%s: the platform's modules could not be read", environment.name, exc_info=True)
            return []
        if not outdated:
            return []
        command = ["odoo", "-c", ODOO_CONFIG_FILE, "-u", ",".join(outdated), "--stop-after-init", "--no-http"]
        result = await self.docker.run_command(environment.container(), command)
        if result.exit_code != 0:
            log.warning("%s: updating %s failed: %s", environment.name, outdated, result.output[-2000:])
            return []
        await self.docker.restart_container(environment.container())
        log.info("%s: updated %s to the image's version", environment.name, ", ".join(outdated))
        return outdated
