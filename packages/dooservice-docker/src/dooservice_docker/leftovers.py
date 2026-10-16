"""What the collector reads of the daemon: containers with their age, volumes by name, image sizes."""

from __future__ import annotations

import asyncio
from datetime import datetime

import docker
from docker.errors import ImageNotFound
import msgspec


class ListedContainer(msgspec.Struct):
    id: str
    name: str
    labels: dict[str, str]
    created: float


class LeftoverListing:
    docker: docker.DockerClient

    async def containers_labelled(self, label: str) -> list[ListedContainer]:
        """Every container carrying a label, running or not, with when it was made."""
        found = await asyncio.to_thread(self.docker.containers.list, all=True, filters={"label": label})
        return [
            ListedContainer(
                id=container.attrs["Id"],
                name=container.name or "",
                labels=dict(container.labels),
                created=datetime.fromisoformat(container.attrs["Created"].rstrip("Z")[:26] + "+00:00").timestamp(),
            )
            for container in found
        ]

    async def volumes_named(self, prefix: str) -> list[str]:
        listed = await asyncio.to_thread(self.docker.volumes.list)
        return [volume.name for volume in listed if (volume.name or "").startswith(prefix)]

    async def image_size(self, image: str) -> int:
        try:
            found = await asyncio.to_thread(self.docker.images.get, image)
        except ImageNotFound:
            return 0
        return int(found.attrs.get("Size", 0))
