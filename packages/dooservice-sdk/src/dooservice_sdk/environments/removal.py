"""Takes an environment off the server, every part of it even when another part fails."""

from __future__ import annotations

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
        docker = self.service.docker
        await self.step(
            "mark it deleted", EnvironmentRepository.update_lifecycle_state(environment.id, LifecycleState.DELETED)
        )
        if environment.container_id:
            await self.step("remove its container", docker.remove_container(environment.container(), force=True))
        await self.step("remove its data volume", docker.remove_volume(f"odoo_data_{environment.id.hex}"))
        await self.step("take it off the pooler", self.service.remove_pooler(environment))
        await self.step("drop its database and roles", self.service.deprovision_postgres(environment))
        await self.step("delete its record", EnvironmentRepository.delete(environment.id))
        await self.step("remove its files", self.remove_files())

    async def step(self, name: str, work: Awaitable[object]) -> None:
        await self.steps.run(f"{self.environment.name}: {name}", work)

    async def remove_files(self) -> None:
        projects_dir = self.service.projects_dir
        if projects_dir is None:
            return
        project = await ProjectRepository.get_by_id(self.environment.project_id)
        environment_dir = SafePaths.folder_within(projects_dir, project.name, self.environment.name)
        if environment_dir.exists():
            shutil.rmtree(environment_dir)
        ConversationHistory(projects_dir.parent).forget_environment(self.environment.id)
