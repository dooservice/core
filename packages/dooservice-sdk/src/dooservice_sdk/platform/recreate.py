"""An environment's container made again, on the pinned image or on one given."""

from __future__ import annotations

from dooservice_db_agent import EnvironmentRepository, ProxyConfigRepository
from dooservice_docker import DockerClient
from dooservice_models import CONTAINER_STOP_TIMEOUT_SECONDS, Environment

from ..environments import EnvironmentService


class ContainerRecreation:
    """Its data is in a named volume and outlives the container; nothing else is touched."""

    def __init__(self, docker: DockerClient, environments: EnvironmentService) -> None:
        self.docker = docker
        self.environments = environments

    async def recreate(
        self, environment: Environment, container: str, image: str, start: bool, network: str = ""
    ) -> None:
        await self.docker.stop_container(container, timeout=CONTAINER_STOP_TIMEOUT_SECONDS)
        await self.docker.remove_container(container, volumes=False)
        proxy_config = await ProxyConfigRepository.get_or_default()
        environment = await self.environments.create_container(environment, proxy_config, image, network)
        await EnvironmentRepository.update_container_id(environment.id, environment.container())
        if start:
            await self.environments.start_container(environment)
