"""The one door the proxy has to Docker.

Traefik faces the internet and reads containers to know where to route. With Docker's
socket mounted, a flaw in it would be root on the server. This answers only the reads
routing needs, refuses every write, and listens on a network only the proxy joins.
"""

from __future__ import annotations

import hashlib
import json

from docker.errors import NotFound

from dooservice_docker import DockerClient
from dooservice_models import (
    DOCKER_API_CONTAINER_NAME,
    DOCKER_API_IMAGE,
    DOCKER_API_NETWORK_NAME,
    DOCKER_API_PORT,
    ContainerSpec,
    ContainerState,
    Healthcheck,
    RestartPolicy,
)
from dooservice_models.constants import CONTAINER_LOG_OPTIONS, SPEC_LABEL

from ..platform.pins import ImagePins
from .constants import DOCKER_API_ALLOWED, FINGERPRINT_LENGTH


class DockerApiService:
    def __init__(self, docker: DockerClient, pins: ImagePins | None = None) -> None:
        self.docker = docker
        self.pins = pins or ImagePins()

    def build_spec(self) -> ContainerSpec:
        made = json.dumps([DOCKER_API_ALLOWED, CONTAINER_LOG_OPTIONS])
        return ContainerSpec(
            image=self.pins.infrastructure("docker-api", DOCKER_API_IMAGE),
            name=DOCKER_API_CONTAINER_NAME,
            env=dict(DOCKER_API_ALLOWED),
            volumes={"/var/run/docker.sock": "/var/run/docker.sock:ro"},
            network=DOCKER_API_NETWORK_NAME,
            healthcheck=Healthcheck(
                test=["CMD-SHELL", f"wget -qO- http://127.0.0.1:{DOCKER_API_PORT}/_ping | grep -q OK"],
                interval_seconds=5,
                timeout_seconds=3,
                retries=5,
                start_period_seconds=3,
            ),
            restart_policy=RestartPolicy.UNLESS_STOPPED,
            labels={SPEC_LABEL: hashlib.sha256(made.encode()).hexdigest()[:FINGERPRINT_LENGTH]},
            log_options=dict(CONTAINER_LOG_OPTIONS),
        )

    async def ensure_running(self) -> None:
        await self.docker.ensure_internal_network(DOCKER_API_NETWORK_NAME)
        try:
            info = await self.docker.inspect_container(DOCKER_API_CONTAINER_NAME)
        except NotFound:
            spec = self.build_spec()
            await self.docker.ensure_image(spec.image)
            await self.docker.start_container(await self.docker.create_container(spec))
            return
        if info.state != ContainerState.RUNNING:
            await self.docker.start_container(DOCKER_API_CONTAINER_NAME)

    async def stop(self) -> None:
        await self.docker.stop_container(DOCKER_API_CONTAINER_NAME)
