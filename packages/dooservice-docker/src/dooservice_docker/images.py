"""What a container runs, and swapping it for another image without losing the old one."""

from __future__ import annotations

import asyncio

import docker
from docker.errors import APIError, ImageNotFound, NotFound


class ContainerImages:
    """Mixed into the client: the questions a platform update asks of the daemon."""

    docker: docker.DockerClient

    async def image_id(self, image: str) -> str:
        """The local id of an image, by tag or digest, or nothing when it is not here."""
        try:
            found = await asyncio.to_thread(self.docker.images.get, image)
        except ImageNotFound:
            return ""
        return found.id or ""

    async def running_image(self, container_id: str) -> str:
        """The id of the image a container was created from, or nothing when there is no container."""
        try:
            container = await asyncio.to_thread(self.docker.containers.get, container_id)
        except NotFound:
            return ""
        return container.attrs.get("Image", "")

    async def health_of(self, container_id: str) -> str:
        """`healthy`, `unhealthy` or `starting` from its healthcheck; `running` or
        another state when it has none; nothing when there is no container."""
        try:
            container = await asyncio.to_thread(self.docker.containers.get, container_id)
        except NotFound:
            return ""
        state = container.attrs.get("State", {})
        return state.get("Health", {}).get("Status") or state.get("Status", "")

    async def rename_container(self, container_id: str, name: str) -> None:
        container = await asyncio.to_thread(self.docker.containers.get, container_id)
        await asyncio.to_thread(container.rename, name)

    async def remove_image(self, image: str) -> bool:
        """Whether it went. Never forced: an image some container still uses stays."""
        try:
            await asyncio.to_thread(self.docker.images.remove, image)
        except (ImageNotFound, APIError):
            return False
        return True

    async def carries(self, name: str, reference: str) -> bool:
        """Whether `name` is here and is exactly what `reference` names, by its digest."""
        try:
            found = await asyncio.to_thread(self.docker.images.get, name)
        except ImageNotFound:
            return False
        digest = reference.partition("@")[2]
        return any(entry.endswith(f"@{digest}") for entry in found.attrs.get("RepoDigests", []))

    async def tag_image(self, image: str, name: str) -> None:
        """Give an image already here another name, `repository:tag`."""
        repository, _, tag = name.rpartition(":")
        found = await asyncio.to_thread(self.docker.images.get, image)
        await asyncio.to_thread(found.tag, repository, tag)
