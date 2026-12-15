"""What a container runs, and swapping it for another image without losing the old one."""

from __future__ import annotations

import asyncio

import docker
from docker.errors import APIError, ImageNotFound, NotFound
import msgspec

from .leftovers import LeftoverListing
from .listing import ImageListing


class ContainerFacts(msgspec.Struct, frozen=True):
    """What one look at a container says: its image, whether it is confined, the folders it
    has mounted for writing and the networks it is on."""

    image: str
    confined: bool
    writable: frozenset[str]
    networks: frozenset[str]


class ContainerImages(ImageListing, LeftoverListing):
    """Mixed into the client: the questions a platform update asks of the daemon."""

    docker: docker.DockerClient

    async def image_id(self, image: str) -> str:
        """The local id of an image, by tag or digest, or nothing when it is not here."""
        try:
            found = await asyncio.to_thread(self.docker.images.get, image)
        except ImageNotFound:
            return ""
        return found.id or ""

    async def facts_of(self, container_id: str) -> ContainerFacts | None:
        """None when there is no such container."""
        try:
            container = await asyncio.to_thread(self.docker.containers.get, container_id)
        except NotFound:
            return None
        attrs = container.attrs
        host = attrs.get("HostConfig") or {}
        mounts = attrs.get("Mounts") or []
        return ContainerFacts(
            image=attrs.get("Image", ""),
            confined="ALL" in (host.get("CapDrop") or []) and "no-new-privileges" in (host.get("SecurityOpt") or []),
            writable=frozenset(mount.get("Destination", "") for mount in mounts if mount.get("RW")),
            networks=frozenset((attrs.get("NetworkSettings") or {}).get("Networks") or {}),
        )

    async def running_image(self, container_id: str) -> str:
        """The id of the image a container was created from, or nothing when there is no container."""
        facts = await self.facts_of(container_id)
        return facts.image if facts else ""

    async def root_dir(self) -> str:
        """Where Docker keeps images, volumes and so PostgreSQL's data; it may be its own disk."""
        info = await asyncio.to_thread(self.docker.info)
        return str(info.get("DockerRootDir") or "")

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

    async def in_use(self, image: str) -> bool:
        """Whether a container, running or not, was made from this image, by name or by id."""
        image_id = image if image.startswith("sha256:") else await self.image_id(image)
        return bool(image_id) and image_id in await self.ids_in_use()

    async def remove_unused(self, image: str) -> bool:
        """Remove an image, or one of its names, only once no container uses it: a name taken
        from an image that still runs leaves `docker ps` showing an id nobody can read."""
        return not await self.in_use(image) and await self.remove_image(image)

    async def tag_image(self, image: str, name: str) -> None:
        """Give an image already here another name, `repository:tag`."""
        repository, _, tag = name.rpartition(":")
        found = await asyncio.to_thread(self.docker.images.get, image)
        await asyncio.to_thread(found.tag, repository, tag)
