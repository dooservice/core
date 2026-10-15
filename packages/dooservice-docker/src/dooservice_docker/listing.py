"""What images are here, what containers were made from, and the names a person reads."""

from __future__ import annotations

import asyncio

import docker
from docker.errors import NotFound


class ImageListing:
    docker: docker.DockerClient

    async def image_name_of(self, container_id: str) -> str:
        """The image a container was made from, as it was named then, or nothing without one."""
        try:
            container = await asyncio.to_thread(self.docker.containers.get, container_id)
        except NotFound:
            return ""
        return container.attrs.get("Config", {}).get("Image", "")

    async def labels_of(self, container_id: str) -> dict[str, str]:
        """The labels a container was made with, or none without one."""
        try:
            container = await asyncio.to_thread(self.docker.containers.get, container_id)
        except NotFound:
            return {}
        return dict(container.labels)

    @staticmethod
    def tag_of(name: str) -> str:
        """`16-20261010` from `ghcr.io/dooservice/dooservice-postgres:16-20261010`; nothing
        from a digest or an id, which no person reads."""
        tail = name.rpartition("/")[2]
        unreadable = "@" in name or name.startswith("sha256:") or ":" not in tail
        return "" if unreadable else tail.rpartition(":")[2]

    async def every_image(self) -> dict[str, list[str]]:
        """Every image here, by id, with each name it goes by — its tags and its digests."""
        listed = await asyncio.to_thread(self.docker.images.list)
        return {image.id or "": [*image.tags, *image.attrs.get("RepoDigests", [])] for image in listed}

    async def ids_in_use(self) -> set[str]:
        """The image of every container here, running or not."""
        containers = await asyncio.to_thread(self.docker.containers.list, all=True)
        return {container.attrs.get("Image", "") for container in containers}
