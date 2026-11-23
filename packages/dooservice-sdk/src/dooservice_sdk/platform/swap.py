"""Replacing a long-lived container with the same one on another image, or not at all."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
import logging

from dooservice_docker import DockerClient
from dooservice_models import ContainerSpec
from dooservice_models.constants import PREVIOUS_CONTAINER_SUFFIX

from ..errors import PlatformStepFailedError
from .health import ContainerHealth

log = logging.getLogger(__name__)


class ContainerSwap:
    """The old container is renamed aside and stopped, not removed, until the new one
    has said it works. When it does not, the new one goes and the old one comes back
    under its own name, as it was."""

    def __init__(self, docker: DockerClient) -> None:
        self.docker = docker
        self.health = ContainerHealth(docker)

    async def replace(
        self,
        step: str,
        spec: ContainerSpec,
        timeout_seconds: int,
        stop_seconds: int,
        port: int = 0,
        works: Callable[[], Awaitable[bool]] | None = None,
    ) -> None:
        """`works` is a further question for a container whose port answering proves little."""
        name = spec.name
        aside = f"{name}{PREVIOUS_CONTAINER_SUFFIX}"
        await self.docker.remove_container(aside, force=True, volumes=False)
        await self.docker.stop_container(name, timeout=stop_seconds)
        await self.docker.rename_container(name, aside)
        try:
            await self.docker.ensure_image(spec.image)
            container = await self.docker.create_container(spec)
            await self.docker.start_container(container)
            healthy = await self.health.wait(name, timeout_seconds, port)
            healthy = healthy and (works is None or await works())
        except Exception as failed:
            await self.restore(name, aside, stop_seconds)
            raise PlatformStepFailedError(step, str(failed)) from failed
        if not healthy:
            await self.restore(name, aside, stop_seconds)
            raise PlatformStepFailedError(step, f"not healthy after {timeout_seconds} seconds")
        await self.docker.remove_container(aside, volumes=False)
        log.info("%s now runs %s", step, spec.image)

    async def restore(self, name: str, aside: str, stop_seconds: int) -> None:
        await self.docker.stop_container(name, timeout=stop_seconds)
        await self.docker.remove_container(name, force=True, volumes=False)
        await self.docker.rename_container(aside, name)
        await self.docker.start_container(name)
        log.warning("%s put back on the image it had", name)
