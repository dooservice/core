"""Keeping the operator images on this server before anybody asks for one.

An operator image is the Odoo image plus Claude Code, opencode and the rest: pulling it
takes longer than anybody would wait with an empty terminal in front of them. So it is
pulled in the background for every Odoo version this server runs development
environments on, when the agent starts and on every platform round. Which image that is the
platform says, once this server has taken one; until then it is the version's tag. The heartbeat
announces which versions are here, and the interface offers operator consoles only
where they are.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
import logging

from dooservice_docker import DockerClient
from dooservice_protocol import OPERATOR_CAPABILITY_PREFIX

from ..platform.pins import ImagePins

log = logging.getLogger(__name__)


class OperatorImages:
    def __init__(
        self,
        docker: DockerClient,
        versions: Callable[[], Awaitable[set[str]]],
        pins: ImagePins | None = None,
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
        return [f"{OPERATOR_CAPABILITY_PREFIX}{version}" for version in sorted(self.present)]

    async def run(self) -> None:
        """Once, when the agent starts; after that each platform round keeps them."""
        try:
            await self.refresh()
        except Exception:
            log.exception("Could not get the operator images")

    async def refresh(self) -> None:
        """What is already here counts at once; what is missing is pulled after."""
        wanted = await self.versions()
        for version in sorted(wanted):
            if await self.docker.image_present(self.image(version)):
                self.present.add(version)
        for version in sorted(wanted):
            try:
                await self.docker.ensure_image(self.image(version))
                self.present.add(version)
            except Exception:
                log.warning("Could not pull %s", self.image(version), exc_info=True)
