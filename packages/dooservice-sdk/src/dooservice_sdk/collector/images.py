"""Images of ours no platform pins and no container uses, with the room each one took."""

from __future__ import annotations

from dooservice_docker import DockerClient
from dooservice_protocol import LeftoverKind, Removed

from ..platform.inventory import ImageInventory, ImageStanding


class ImageLeftovers:
    def __init__(self, docker: DockerClient, inventory: ImageInventory) -> None:
        self.docker = docker
        self.inventory = inventory

    async def collect(self) -> list[Removed]:
        sizes = {
            row.image_id: await self.docker.image_size(row.image_id)
            for row in await self.inventory.rows()
            if row.standing == ImageStanding.LEFT_OVER
        }
        return [
            Removed(kind=LeftoverKind.IMAGE, name=row.names[0], freed_bytes=sizes.get(row.image_id, 0))
            for row in await self.inventory.clean()
        ]
