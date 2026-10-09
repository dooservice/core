"""The platform's images on this server, each with where it stands, and the safe way to
let go of what is left over — what `docker prune` gets wrong, since it neither knows
what the agent just downloaded nor which names a person needs to read.

Only images of ours are looked at: the platform's repositories, and those servers ran
before it pinned them. Anybody else's images on the server are never listed or touched.
"""

from __future__ import annotations

from enum import StrEnum

import msgspec

from dooservice_docker import DockerClient
from dooservice_models import PGDOG_IMAGE, POSTGRES_IMAGE, TRAEFIK_IMAGE
from dooservice_models.constants import ODOO_IMAGE, OPERATOR_IMAGE, TRAEFIK_UNPINNED

from .pins import ImagePins


class ImageStanding(StrEnum):
    PINNED = "pinned"
    PREVIOUS = "previous"
    IN_USE = "in use"
    LEFT_OVER = "left over"


class ImageRow(msgspec.Struct):
    image_id: str
    names: list[str]
    standing: ImageStanding


class ImageInventory:
    def __init__(self, docker: DockerClient, pins: ImagePins) -> None:
        self.docker = docker
        self.pins = pins

    @staticmethod
    def repository_of(name: str) -> str:
        """`traefik` from `traefik:v3.7.14` and from `traefik@sha256:…`."""
        if "@" in name:
            return name.partition("@")[0]
        tail = name.rpartition("/")[2]
        return name.rpartition(":")[0] if ":" in tail else name

    def ours(self) -> set[str]:
        document = self.pins.document
        held = (*document.infrastructure.values(), *document.odoo.values(), *document.operator.values())
        before = (POSTGRES_IMAGE, PGDOG_IMAGE, TRAEFIK_IMAGE, TRAEFIK_UNPINNED)
        return {record.image.repository for record in held} | {self.repository_of(name) for name in before} | {
            ODOO_IMAGE,
            OPERATOR_IMAGE,
        }

    async def rows(self) -> list[ImageRow]:
        ours, used = self.ours(), await self.docker.ids_in_use()
        pinned = set(self.pins.document.aliases())
        previous = set(self.pins.document.retired)
        rows: list[ImageRow] = []
        for image_id, names in (await self.docker.every_image()).items():
            mine = [name for name in names if self.repository_of(name) in ours]
            if not mine:
                continue
            if pinned & set(mine):
                standing = ImageStanding.PINNED
            elif previous & set(mine):
                standing = ImageStanding.PREVIOUS
            elif image_id in used:
                standing = ImageStanding.IN_USE
            else:
                standing = ImageStanding.LEFT_OVER
            rows.append(ImageRow(image_id=image_id, names=sorted(mine), standing=standing))
        return sorted(rows, key=lambda row: (list(ImageStanding).index(row.standing), row.names))

    async def clean(self) -> list[ImageRow]:
        """Remove what is left over: ours, pinned by no platform, kept for none and used by no
        container. What goes is said; the daemon still refuses whatever turns out in use."""
        removed: list[ImageRow] = []
        for row in await self.rows():
            if row.standing == ImageStanding.LEFT_OVER:
                gone = [name for name in row.names if await self.docker.remove_unused(name)]
                if gone:
                    removed.append(row)
        return removed
