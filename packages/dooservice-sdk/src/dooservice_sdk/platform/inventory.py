"""The platform's images on this server, each with where it stands, and the safe way to
let go of what is left over — what `docker prune` gets wrong, since it neither knows
what the agent just downloaded nor which names a person needs to read.

Only images of ours are looked at: our own repositories, and of anybody else's only what
a platform pinned or servers ran before it. Any other image on the server is never listed
or touched, even another Traefik.
"""

from __future__ import annotations

from enum import StrEnum

import msgspec

from dooservice_docker import DockerClient
from dooservice_models import PGDOG_IMAGE, POSTGRES_IMAGE, TRAEFIK_IMAGE
from dooservice_models.constants import ODOO_IMAGE, OPERATOR_IMAGE, TRAEFIK_UNPINNED

from .pins import ImagePins

OUR_REPOSITORIES = (ODOO_IMAGE, OPERATOR_IMAGE, POSTGRES_IMAGE.rpartition(":")[0])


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
        bare = name.partition("@")[0]
        return bare.rpartition(":")[0] if ":" in bare.rpartition("/")[2] else bare

    def ours(self, name: str) -> bool:
        """Every image of the platform's own repositories — Odoo, console, Postgres; of any
        other — Traefik, PgDog, the orchestrator — only the names a platform pinned and the
        ones servers ran before platforms pinned anything."""
        if self.repository_of(name) in OUR_REPOSITORIES:
            return True
        document = self.pins.document
        pinned = {*document.aliases(), *document.aliases().values(), *document.retired}
        return name in pinned | {PGDOG_IMAGE, TRAEFIK_IMAGE, TRAEFIK_UNPINNED}

    async def rows(self) -> list[ImageRow]:
        used = await self.docker.ids_in_use()
        pinned = set(self.pins.document.aliases())
        previous = set(self.pins.document.retired)
        rows: list[ImageRow] = []
        for image_id, names in (await self.docker.every_image()).items():
            mine = [name for name in names if self.ours(name)]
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
