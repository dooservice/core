"""Taking away what a provision or a clone created, when it did not finish.

Everything such a job makes is named after the new environment's id — its container, its
volume, its database, its role, its pooler entry — so removing those can never reach an
environment that already existed. Its folder is named after the environment instead, and a
production environment's folder is the project's name, so the folder only goes when no
saved environment of the project answers to it.

Each step is tried on its own: one that fails is reported, and the others still run.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import shutil

from dooservice_db_agent import EnvironmentRepository, ProjectRepository
from dooservice_models import Environment

from ..paths import SafePaths
from .removal_steps import RemovalSteps
from .service import EnvironmentService


class EnvironmentRollback:
    def __init__(self, environments: EnvironmentService) -> None:
        self.environments = environments

    async def undo(self, environment: Environment, files: list[str] | None = None) -> list[str]:
        """Remove what was made for `environment`; returns the steps that could not be done."""
        steps = RemovalSteps(f"environment {environment.name}")
        await self.environments.take_down(environment, steps.run)
        await steps.run("remove its folder", self.remove_folder(environment))
        for leftover in files or []:
            Path(leftover).unlink(missing_ok=True)
        return steps.failures

    async def remove_folder(self, environment: Environment) -> None:
        if await EnvironmentRepository.exists_with_name(environment.project_id, environment.name):
            return
        project = await ProjectRepository.get_by_id(environment.project_id)
        folder = SafePaths.folder_within(self.environments.projects_dir, project.name, environment.name)
        if folder.exists():
            await asyncio.to_thread(shutil.rmtree, folder)
