"""Taking away what a provision or a clone created, when it did not finish.

Everything such a job makes is named after the new environment's id — its container, its
volume, its database, its role, its pooler entry — so removing those can never reach an
environment that already existed. Its folder is named after the environment instead, and a
production environment's folder is the project's name, so the folder only goes when no
saved environment of the project answers to it.

Each step is tried on its own: one that fails is reported, and the others still run.
"""

from __future__ import annotations

import logging
from pathlib import Path
import shutil

from dooservice_db_agent import EnvironmentRepository, ProjectRepository
from dooservice_models import Environment

from ..paths import SafePaths
from .odoo import OdooContainer
from .service import EnvironmentService

log = logging.getLogger(__name__)


class EnvironmentRollback:
    def __init__(self, environments: EnvironmentService) -> None:
        self.environments = environments

    async def undo(self, environment: Environment, files: list[str] | None = None) -> list[str]:
        """Remove what was made for `environment`; returns the steps that could not be done."""
        service = self.environments
        config = environment.config
        steps = {
            "container": lambda: service.docker.remove_container(OdooContainer.container_name(environment), force=True),
            "volume": lambda: service.docker.remove_volume(f"odoo_data_{environment.id.hex}"),
            "pooler": lambda: service.pgdog.remove_database(config.pg_db_name, config.pg_db_user),
            "database": lambda: service.pg.deprovision_environment(config.pg_db_name, config.pg_db_user),
            "former role": lambda: service.pg.drop_role(service.former_case_role(config.pg_db_user)),
            "folder": lambda: self.remove_folder(environment),
        }
        failed = []
        for step, run in steps.items():
            try:
                await run()
            except Exception:
                log.warning("Could not remove the %s of %s", step, environment.name, exc_info=True)
                failed.append(step)
        for leftover in files or []:
            Path(leftover).unlink(missing_ok=True)
        return failed

    async def remove_folder(self, environment: Environment) -> None:
        if self.environments.projects_dir is None:
            return
        if await EnvironmentRepository.exists_with_name(environment.project_id, environment.name):
            return
        project = await ProjectRepository.get_by_id(environment.project_id)
        folder = SafePaths.folder_within(self.environments.projects_dir, project.name, environment.name)
        if folder.exists():
            shutil.rmtree(folder)
