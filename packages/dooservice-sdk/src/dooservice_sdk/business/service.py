"""A project's reading as the jobs see it: which environment is production, refresh it, read it."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import msgspec

from dooservice_db_agent import EnvironmentRepository, ProjectRepository
from dooservice_docker import DockerClient
from dooservice_models import Environment, EnvironmentMode
from dooservice_protocol import ReadingResult

from .errors import NoProductionError
from .refresh import ReadingRefresh
from .store import BusinessStore


class BusinessService:
    def __init__(self, docker: DockerClient, projects_dir: Path) -> None:
        self.docker = docker
        self.projects_dir = projects_dir

    @staticmethod
    async def production(project_name: str) -> Environment:
        project = await ProjectRepository.get_by_name(project_name)
        for environment in await EnvironmentRepository.list_for_project(project.id):
            if environment.mode == EnvironmentMode.PRODUCTION:
                return environment
        raise NoProductionError(project_name)

    @staticmethod
    async def located(environment_id: str) -> tuple[Environment, str]:
        """An environment by its id, with the name of its project."""
        environment = await EnvironmentRepository.get(UUID(environment_id))
        project = await ProjectRepository.get_by_id(environment.project_id)
        return environment, project.name

    def store(self, project_name: str) -> BusinessStore:
        return BusinessStore(self.projects_dir, project_name)

    async def refresh(self, project_name: str, environment: Environment, reason: str) -> ReadingResult:
        return await ReadingRefresh(self.docker, self.projects_dir).run(project_name, environment, reason)

    async def refresh_production(self, project_name: str, reason: str) -> ReadingResult:
        return await self.refresh(project_name, await self.production(project_name), reason)

    def reading(self, project_name: str) -> ReadingResult | None:
        document = self.store(project_name).read(self.store(project_name).reading)
        return msgspec.convert(document, ReadingResult) if document else None
