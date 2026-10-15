"""The status page's container: it reads the cards the agent writes and nothing else."""

from __future__ import annotations

from pathlib import Path

from docker.errors import NotFound

from dooservice_docker import DockerClient
from dooservice_models import DOOSERVICE_NETWORK_NAME, ContainerSpec, ContainerState, RestartPolicy
from dooservice_models.constants import STATUS_CONTAINER_NAME, STATUS_IMAGE

from ..platform.pins import ImagePins
from ..status.constants import DIRECTORY_MODE, STATUS_MEMORY, STATUS_MOUNT
from .service_status import ServiceStatus


class StatusPageService:
    def __init__(
        self,
        docker: DockerClient,
        cards_dir: Path,
        network_name: str = DOOSERVICE_NETWORK_NAME,
        pins: ImagePins | None = None,
    ) -> None:
        self.docker = docker
        self.cards_dir = cards_dir
        self.network_name = network_name
        self.pins = pins or ImagePins()

    def build_spec(self) -> ContainerSpec:
        return ContainerSpec(
            image=self.pins.infrastructure("status", STATUS_IMAGE),
            name=STATUS_CONTAINER_NAME,
            volumes={str(self.cards_dir): STATUS_MOUNT},
            network=self.network_name,
            restart_policy=RestartPolicy.UNLESS_STOPPED,
            mem_limit=STATUS_MEMORY,
            memswap_limit=STATUS_MEMORY,
        )

    async def ensure_running(self) -> None:
        await self.docker.ensure_network(self.network_name)
        self.cards_dir.mkdir(parents=True, exist_ok=True)
        self.cards_dir.chmod(DIRECTORY_MODE)
        try:
            info = await self.docker.inspect_container(STATUS_CONTAINER_NAME)
        except NotFound:
            spec = self.build_spec()
            await self.docker.ensure_image(spec.image)
            container_id = await self.docker.create_container(spec)
            await self.docker.start_container(container_id)
            return
        if info.state != ContainerState.RUNNING:
            await self.docker.start_container(STATUS_CONTAINER_NAME)

    async def stop(self) -> None:
        await self.docker.stop_container(STATUS_CONTAINER_NAME)

    async def destroy(self) -> None:
        await self.docker.remove_container(STATUS_CONTAINER_NAME, force=True)

    async def status(self) -> ServiceStatus:
        try:
            info = await self.docker.inspect_container(STATUS_CONTAINER_NAME)
        except NotFound:
            return ServiceStatus(name="status", running=False)
        return ServiceStatus(name="status", running=info.state == ContainerState.RUNNING, container_id=info.id)
