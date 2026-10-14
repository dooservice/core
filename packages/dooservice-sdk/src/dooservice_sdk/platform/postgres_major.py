"""PostgreSQL is only replaced within the major version its data was written by.

Another major reads the data in another format, which takes a migration of its own.
"""

from __future__ import annotations

from dooservice_docker import DockerClient
from dooservice_models import POSTGRES_CONTAINER_NAME, POSTGRES_DATA_DIR

from ..errors import PostgresMajorChangeError
from .pins import ImagePins


class PostgresMajor:
    def __init__(self, docker: DockerClient, pins: ImagePins) -> None:
        self.docker = docker
        self.pins = pins

    async def check(self) -> None:
        """The major the data was written by, from the data itself, against the pinned tag."""
        pinned = self.pins.pinned_infrastructure("postgres")
        if pinned is None:
            return
        answer = await self.docker.run_command(POSTGRES_CONTAINER_NAME, ["cat", f"{POSTGRES_DATA_DIR}/PG_VERSION"])
        running = answer.output.strip()
        if answer.exit_code == 0 and running and running != self.major_of(pinned.tag):
            raise PostgresMajorChangeError(running, pinned.tag)

    @staticmethod
    def major_of(tag: str) -> str:
        """The major a PostgreSQL tag names: `16`, `16.4` and `16-20261009-3` are all 16."""
        return tag.split("-", 1)[0].split(".", 1)[0]
