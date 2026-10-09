"""Keeping the operator images on this server before anybody asks for one.

An operator image is the Odoo image plus Claude Code, opencode and the rest: pulling it
takes longer than anybody would wait with an empty terminal in front of them. So it is
pulled in the background for every Odoo version this server runs development
environments on. Which image that is the platform says, by digest, once this server has
taken one; until then it is the version's tag, refreshed now and then. The heartbeat
announces which versions are here, and the interface offers operator consoles only
where they are.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import logging

from dooservice_docker import DockerClient
from dooservice_models.constants import OPERATOR_IMAGE_REFRESH_SECONDS

from ..platform.pins import ImagePins

log = logging.getLogger(__name__)

CAPABILITY_PREFIX = "operator/"


class OperatorImages:
    def __init__(
        self, docker: DockerClient, versions: Callable[[], Awaitable[set[str]]], pins: ImagePins | None = None,
    ) -> None:
        self.docker = docker
        self.versions = versions
        self.pins = pins or ImagePins()
        self.present: set[str] = set()

    def image(self, odoo_version: str) -> str:
        return self.pins.operator(odoo_version)

    def has(self, odoo_version: str) -> bool:
        return odoo_version in self.present

    def capabilities(self) -> list[str]:
        return [f"{CAPABILITY_PREFIX}{version}" for version in sorted(self.present)]

    async def run(self) -> None:
        while True:
            try:
                await self.refresh()
            except Exception:
                log.exception("Could not refresh the operator images")
            await asyncio.sleep(OPERATOR_IMAGE_REFRESH_SECONDS)

    async def refresh(self) -> None:
        """What is already here counts at once; the pull that follows only updates it. A
        pinned image is only made sure of: its digest does not change under its name."""
        wanted = await self.versions()
        for version in sorted(wanted):
            if await self.docker.image_present(self.image(version)):
                self.present.add(version)
        for version in sorted(wanted):
            image = self.image(version)
            try:
                if image in self.docker.aliases():
                    await self.docker.ensure_image(image)
                else:
                    await self.docker.pull_image(image)
                self.present.add(version)
            except Exception:
                log.warning("Could not pull %s", self.image(version), exc_info=True)
