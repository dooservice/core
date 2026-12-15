"""Takes an environment off the server, every part of it even when another part fails."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
import shutil
from typing import TYPE_CHECKING

from dooservice_db_agent import EnvironmentRepository, ProjectRepository
from dooservice_models import Environment, LifecycleState

from ..console.history import ConversationHistory
from ..paths import SafePaths
from .removal_steps import RemovalSteps

if TYPE_CHECKING:
    from .service import EnvironmentService


class EnvironmentRemoval:
    """The parts of one environment, removed in order, each one attempted whatever came before.

    It is marked deleted first, so a backup that comes around while the rest is still
    going, or after it broke off, leaves it alone.
    """

    def __init__(self, service: EnvironmentService, environment: Environment, steps: RemovalSteps) -> None:
        self.service = service
        self.environment = environment
        self.steps = steps

    async def remove(self) -> None:
        environment = self.environment
        await self.step(
            "mark it deleted", EnvironmentRepository.update_lifecycle_state(environment.id, LifecycleState.DELETED)
        )
        await self.service.take_down(environment, self.step)
        await self.step("delete its record", EnvironmentRepository.delete(environment.id))
        await self.step("remove its files", self.remove_files())

    async def step(self, name: str, work: Awaitable[object]) -> None:
        await self.steps.run(f"{self.environment.name}: {name}", work)

    async def remove_files(self) -> None:
        projects_dir = self.service.projects_dir
        project = await ProjectRepository.get_by_id(self.environment.project_id)
        environment_dir = SafePaths.folder_within(projects_dir, project.name, self.environment.name)
        if environment_dir.exists():
            await asyncio.to_thread(shutil.rmtree, environment_dir)
        ConversationHistory(projects_dir.parent).forget_environment(self.environment.id)
