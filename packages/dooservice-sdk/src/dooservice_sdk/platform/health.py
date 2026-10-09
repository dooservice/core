"""Waiting for a container that was just replaced to say it works."""

from __future__ import annotations

import asyncio
import time

from dooservice_docker import DockerClient
from dooservice_models.constants import HEALTH_POLL_SECONDS

HEALTHY = "healthy"
UNHEALTHY = "unhealthy"
RUNNING = "running"
EXITED_STATES = ("exited", "dead")


class ContainerHealth:
    """`healthy` from its own healthcheck when it has one. One without a healthcheck —
    Traefik — is asked a question of its own as well: whether its port answers."""

    def __init__(self, docker: DockerClient) -> None:
        self.docker = docker

    async def wait(self, container: str, timeout_seconds: int, port: int = 0) -> bool:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            status = await self.docker.health_of(container)
            if status == HEALTHY:
                return True
            if status == UNHEALTHY or status in EXITED_STATES or not status:
                return False
            if status == RUNNING and port and await self.answers(port):
                return True
            await asyncio.sleep(HEALTH_POLL_SECONDS)
        return False

    @staticmethod
    async def answers(port: int) -> bool:
        try:
            _, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), HEALTH_POLL_SECONDS)
        except (OSError, TimeoutError):
            return False
        writer.close()
        return True
