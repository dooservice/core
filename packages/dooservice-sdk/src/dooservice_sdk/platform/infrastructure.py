"""The shared containers of a server, taken to the images the platform pins, one at a time.

One at a time so a failure never leaves two pieces touched: each is replaced, asked
whether it works and put back when it does not, before the next is looked at. PostgreSQL
goes last, being the one every environment stops for, and only within its major version:
another major reads the data in another format, which takes a migration of its own.
"""

from __future__ import annotations

from dooservice_transport.protocol.server_state import ComponentState

from dooservice_docker import DockerClient
from dooservice_models import POSTGRES_CONTAINER_NAME, POSTGRES_DATA_DIR, ContainerSpec
from dooservice_models.constants import (
    CONTAINER_STOP_TIMEOUT_SECONDS,
    INFRASTRUCTURE_HEALTH_TIMEOUT_SECONDS,
    INFRASTRUCTURE_ORDER,
    POSTGRES_STOP_TIMEOUT_SECONDS,
)

from ..bootstrap import Bootstrap
from ..errors import PostgresMajorChangeError
from .swap import ContainerSwap


class InfrastructureUpdate:
    def __init__(self, docker: DockerClient, bootstrap: Bootstrap) -> None:
        self.docker = docker
        self.bootstrap = bootstrap
        self.swap = ContainerSwap(docker)

    def spec_of(self, component: str) -> ContainerSpec:
        match component:
            case "postgres":
                return self.bootstrap.postgres.build_spec()
            case "pgdog":
                return self.bootstrap.pgdog.build_spec()
            case _:
                return self.bootstrap.proxy.build_spec()

    def port_of(self, component: str) -> int:
        """What to knock on for a component with no healthcheck of its own."""
        return self.bootstrap.proxy_config.https_port if component == "traefik" else 0

    async def states(self) -> dict[str, ComponentState]:
        """Each component as it is: what it runs, and whether that is what is pinned."""
        states: dict[str, ComponentState] = {}
        for component in INFRASTRUCTURE_ORDER:
            spec = self.spec_of(component)
            running = await self.docker.running_image(spec.name)
            wanted = await self.docker.image_id(spec.image)
            health = await self.docker.health_of(spec.name)
            pinned = self.bootstrap.pins.pinned_infrastructure(component)
            states[component] = ComponentState(
                running=running.removeprefix("sha256:")[:12],
                current=pinned is None or (bool(running) and running == wanted),
                healthy=health in ("healthy", "running"),
                revision=self.docker.tag_of(await self.docker.image_name_of(spec.name)),
                pinned=pinned.tag if pinned else "",
            )
        return states

    async def outdated(self) -> list[str]:
        """What runs something other than its pin and has a container to replace."""
        states = await self.states()
        return [name for name in INFRASTRUCTURE_ORDER if states[name].running and not states[name].current]

    async def apply(self, component: str) -> None:
        spec = self.spec_of(component)
        if component == "postgres":
            await self.check_postgres_major(spec)
        stop_seconds = POSTGRES_STOP_TIMEOUT_SECONDS if component == "postgres" else CONTAINER_STOP_TIMEOUT_SECONDS
        await self.swap.replace(
            component, spec, INFRASTRUCTURE_HEALTH_TIMEOUT_SECONDS, stop_seconds, self.port_of(component)
        )

    async def check_postgres_major(self, spec: ContainerSpec) -> None:
        """The major the data was written by, from the data itself, against the pinned tag."""
        pinned = self.bootstrap.pins.pinned_infrastructure("postgres")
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
