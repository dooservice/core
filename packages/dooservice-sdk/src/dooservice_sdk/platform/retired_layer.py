"""What the retired business layer left in an environment, cleared as it takes a new image.

The layer installed `dooservice_brain` in the customer's Odoo, read production through a
role of its own, rehearsed on a `<database>_test` copy and kept its reading beside the
project. When an environment takes a new image, whatever of that it still has goes. Each
part is skipped when there is nothing to clear, so a second run changes nothing, and a part
that fails is logged and leaves the environment as it was.
"""

from __future__ import annotations

import logging
from pathlib import Path
import shutil
from typing import Protocol

from dooservice_db_agent import ProjectRepository
from dooservice_models import Environment
from dooservice_models.container import ExecResult

from ..environments.constants import ODOO_CONFIG_FILE
from .constants import (
    RETIRED_FOLDERS,
    RETIRED_MODULE,
    RETIRED_READER_ROLE,
    RETIRED_TEST_COPY_SUFFIX,
    RETIRED_UNINSTALL,
)

log = logging.getLogger(__name__)


class Containers(Protocol):
    async def run_command(self, container_id: str, command: list[str]) -> ExecResult: ...
    async def restart_container(self, container_id: str) -> None: ...


class Postgres(Protocol):
    async def rows(self, query: str, database: str = "postgres") -> list[list[str]]: ...
    async def drop_database(self, database: str) -> None: ...


class RetiredBusinessLayer:
    def __init__(self, docker: Containers, pg: Postgres, projects_dir: Path | None) -> None:
        self.docker = docker
        self.pg = pg
        self.projects_dir = projects_dir

    async def clear(self, environment: Environment) -> None:
        database = environment.config.pg_db_name
        try:
            await self.uninstall(environment, database)
            await self.revoke(database)
            await self.pg.drop_database(f"{database}{RETIRED_TEST_COPY_SUFFIX}")
        except RuntimeError:
            log.warning("%s: what the business layer left could not be cleared", environment.name, exc_info=True)
        await self.forget(environment)

    async def uninstall(self, environment: Environment, database: str) -> None:
        installed = f"SELECT 1 FROM ir_module_module WHERE name = '{RETIRED_MODULE}' AND state = 'installed'"
        if not await self.pg.rows(installed, database):
            return
        shell = f'echo "{RETIRED_UNINSTALL}" | odoo shell -c {ODOO_CONFIG_FILE} --no-http'
        result = await self.docker.run_command(environment.container(), ["sh", "-c", shell])
        if result.exit_code != 0:
            log.warning("%s: uninstalling %s failed: %s", environment.name, RETIRED_MODULE, result.output[-2000:])
            return
        await self.docker.restart_container(environment.container())
        log.info("%s: %s uninstalled", environment.name, RETIRED_MODULE)

    async def revoke(self, database: str) -> None:
        """The role's grants in this database go; the role itself goes once no database keeps one."""
        role = f"SELECT 1 FROM pg_roles WHERE rolname = '{RETIRED_READER_ROLE}'"
        if not await self.pg.rows(role):
            return
        await self.pg.rows(f"DROP OWNED BY {RETIRED_READER_ROLE}", database)
        try:
            await self.pg.rows(f"DROP ROLE IF EXISTS {RETIRED_READER_ROLE}")
        except RuntimeError:
            log.info("%s is still granted in another database; it goes with the last one", RETIRED_READER_ROLE)

    async def forget(self, environment: Environment) -> None:
        if self.projects_dir is None:
            return
        project = await ProjectRepository.get_by_id(environment.project_id)
        for name in RETIRED_FOLDERS:
            shutil.rmtree(self.projects_dir / project.name / name, ignore_errors=True)
