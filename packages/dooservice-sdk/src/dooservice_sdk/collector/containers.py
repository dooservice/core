"""Containers of environments nobody owns, their data volumes, and bridges a console left behind."""

from __future__ import annotations

import time

from dooservice_docker import DockerClient
from dooservice_models import BRIDGE_LABEL_SESSION
from dooservice_models.constants import LABEL_ENVIRONMENT_ID
from dooservice_protocol import LeftoverKind, Removed

from .constants import MINIMUM_AGE_SECONDS, VOLUME_PREFIX
from .owners import Owners


class ContainerLeftovers:
    def __init__(self, docker: DockerClient) -> None:
        self.docker = docker

    async def collect(self, owners: Owners) -> list[Removed]:
        removed: list[Removed] = []
        settled = time.time() - MINIMUM_AGE_SECONDS
        for container in await self.docker.containers_labelled(LABEL_ENVIRONMENT_ID):
            owner = owners.hex_of(container.labels.get(LABEL_ENVIRONMENT_ID, ""))
            if owner and owner not in owners.environment_ids and container.created < settled:
                await self.docker.remove_container(container.id, force=True)
                removed.append(Removed(kind=LeftoverKind.CONTAINER, name=container.name))
        for container in await self.docker.containers_labelled(BRIDGE_LABEL_SESSION):
            session = container.labels.get(BRIDGE_LABEL_SESSION, "").lower()
            if session not in owners.sessions and container.created < settled:
                await self.docker.remove_container(container.id, force=True)
                removed.append(Removed(kind=LeftoverKind.CONTAINER, name=container.name))
        for volume in await self.docker.volumes_named(VOLUME_PREFIX):
            if volume.removeprefix(VOLUME_PREFIX) not in owners.environment_ids:
                await self.docker.remove_volume(volume)
                removed.append(Removed(kind=LeftoverKind.VOLUME, name=volume))
        return removed
