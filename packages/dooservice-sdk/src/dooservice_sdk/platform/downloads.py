"""Everything a platform needs on this server, downloaded before anything is touched.

The long part, and the one that cuts nothing off: a server that loses its network half
way has changed nothing yet, and tries again an hour later. It only starts with room for
it — a disk that fills while pulling stops Postgres along with everything else.
"""

from __future__ import annotations

from pathlib import Path
import shutil

from docker.errors import APIError
from dooservice_transport.releases import PinnedImage, PlatformImages

from dooservice_db_agent import EnvironmentRepository
from dooservice_docker import DockerClient, DockerError
from dooservice_models import EnvironmentMode, LifecycleState
from dooservice_models.constants import PLATFORM_MIN_FREE_DISK_GB

from .constants import BYTES_PER_GB


class PlatformDownloads:
    def __init__(self, docker: DockerClient, data_dir: Path) -> None:
        self.docker = docker
        self.data_dir = data_dir

    def room_left(self) -> str:
        """Why there is no room to start, or nothing when there is."""
        free_gb = shutil.disk_usage(self.data_dir).free / BYTES_PER_GB
        if free_gb < PLATFORM_MIN_FREE_DISK_GB:
            return f"disk: {free_gb:.1f} GB free, {PLATFORM_MIN_FREE_DISK_GB} GB needed"
        return ""

    @staticmethod
    async def wanted(images: PlatformImages) -> list[PinnedImage]:
        """The shared images, and the Odoo and console images of the versions in use here."""
        live = [
            environment
            for environment in await EnvironmentRepository.list_all()
            if environment.lifecycle_state == LifecycleState.ACTIVE
        ]
        odoo_versions = {environment.odoo_version for environment in live}
        console_versions = {
            environment.odoo_version for environment in live if environment.mode == EnvironmentMode.DEVELOPMENT
        }
        wanted = list(images.infrastructure.values())
        wanted += [image for version, image in images.odoo.items() if version in odoo_versions]
        wanted += [image for version, image in images.operator.items() if version in console_versions]
        return wanted

    async def fetch(self, images: PlatformImages) -> str:
        """Pull what is missing, by name and checked by digest. Says what could not be
        pulled, or nothing when all is here."""
        for image in await self.wanted(images):
            if await self.docker.carries(image.label, image.reference):
                continue
            try:
                await self.docker.ensure_image(image.label, image.reference)
            except (DockerError, APIError, OSError) as failed:
                return f"pull {image.label}: {failed}"
        return ""
