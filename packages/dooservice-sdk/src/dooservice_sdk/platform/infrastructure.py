"""The shared containers of a server, taken to the images the platform pins, one at a time.

One at a time so a failure never leaves two pieces touched: each is replaced, asked
whether it works and put back when it does not, before the next is looked at. PostgreSQL
goes last, being the one every environment stops for, and only within its major version:
another major reads the data in another format, which takes a migration of its own.
"""

from __future__ import annotations

from dooservice_transport.protocol.server_state import ComponentState

from dooservice_docker import DockerClient
from dooservice_models import DOCKER_API_CONTAINER_NAME, DOCKER_API_PORT, ContainerSpec
from dooservice_models.constants import (
    CONTAINER_STOP_TIMEOUT_SECONDS,
    INFRASTRUCTURE_HEALTH_TIMEOUT_SECONDS,
    INFRASTRUCTURE_ORDER,
    POSTGRES_STOP_TIMEOUT_SECONDS,
    SPEC_LABEL,
)

from ..bootstrap import Bootstrap
from ..environments.tenant_network import TenantNetworks
from ..errors import PlatformStepFailedError
from .health import ContainerHealth
from .postgres_major import PostgresMajor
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
            case "status":
                return self.bootstrap.status_page.build_spec()
            case "docker-api":
                return self.bootstrap.docker_api.build_spec()
            case _:
                self.bootstrap.proxy.ensure_acme_storage()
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
            same_image = pinned is None or (bool(running) and running == wanted)
            states[component] = ComponentState(
                running=running.removeprefix("sha256:")[:12],
                current=same_image and await self.same_settings(spec),
                healthy=health in ("healthy", "running"),
                revision=self.docker.tag_of(await self.docker.image_name_of(spec.name)),
                pinned=pinned.tag if pinned else "",
            )
        return states

    async def same_settings(self, spec: ContainerSpec) -> bool:
        """Whether the container was made with the settings this agent would make it with now.
        One made before its spec carried a fingerprint has none, and is made again."""
        wanted = spec.labels.get(SPEC_LABEL, "")
        if not wanted:
            return True
        return (await self.docker.labels_of(spec.name)).get(SPEC_LABEL, "") == wanted

    async def docker_api_ready(self) -> None:
        """Up before the proxy moves onto it: without it the proxy would route nothing."""
        await self.bootstrap.docker_api.ensure_running()
        if not await ContainerHealth(self.docker).wait(
            DOCKER_API_CONTAINER_NAME, INFRASTRUCTURE_HEALTH_TIMEOUT_SECONDS
        ):
            raise PlatformStepFailedError("docker-api", "not healthy")

    async def proxy_reads_docker(self) -> bool:
        """A proxy that listens but cannot read Docker answers 404 for every instance."""
        url = f"http://{DOCKER_API_CONTAINER_NAME}:{DOCKER_API_PORT}/_ping"
        result = await self.docker.run_command(self.bootstrap.proxy_config.container_name, ["wget", "-qO-", url])
        return result.exit_code == 0 and "OK" in result.output

    async def outdated(self) -> list[str]:
        """What runs something other than its pin and has a container to replace."""
        states = await self.states()
        return [name for name in INFRASTRUCTURE_ORDER if states[name].running and not states[name].current]

    async def apply(self, component: str) -> None:
        spec = self.spec_of(component)
        if component == "postgres":
            await PostgresMajor(self.docker, self.bootstrap.pins).check()
        if component == "traefik":
            await self.docker_api_ready()
        if component in ("traefik", "pgdog"):
            spec.more_networks = [*spec.more_networks, *await TenantNetworks(self.docker).names()]
        stop_seconds = POSTGRES_STOP_TIMEOUT_SECONDS if component == "postgres" else CONTAINER_STOP_TIMEOUT_SECONDS
        await self.swap.replace(
            component,
            spec,
            INFRASTRUCTURE_HEALTH_TIMEOUT_SECONDS,
            stop_seconds,
            self.port_of(component),
            self.proxy_reads_docker if component == "traefik" else None,
        )
        if component == "postgres":
            await self.bootstrap.postgres.ensure_extensions()
