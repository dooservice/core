"""Containers of environments nobody owns and their data volumes."""

from __future__ import annotations

import time

from dooservice_docker import DockerClient
from dooservice_models.constants import LABEL_ENVIRONMENT_ID, ODOO_DATA_VOLUME_PREFIX
from dooservice_protocol import LeftoverKind, Removed

from .constants import MINIMUM_AGE_SECONDS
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
        for volume in await self.docker.volumes_named(ODOO_DATA_VOLUME_PREFIX):
            if volume.removeprefix(ODOO_DATA_VOLUME_PREFIX) not in owners.environment_ids:
                await self.docker.remove_volume(volume)
                removed.append(Removed(kind=LeftoverKind.VOLUME, name=volume))
        return removed
