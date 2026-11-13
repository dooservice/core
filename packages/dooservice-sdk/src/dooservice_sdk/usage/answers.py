"""Whether a production Odoo answers, asked of Odoo rather than of its container.

Its healthcheck asks `/web/health`, which keeps passing while Odoo cannot open its
database or load its modules: the container looks healthy and every visitor gets an
error page. The login page needs both, so it is what is asked. Only production is
asked, only while its container is up, and only a run of failures counts.
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

from docker.errors import DockerException

from dooservice_docker.errors import DockerError
from dooservice_models import EnvironmentMode, EnvironmentState

from .constants import ANSWER_POLL_SECONDS, FAILED_FROM_STATUS, FAILING_AFTER_PROBES, PROBE_COMMAND

if TYPE_CHECKING:
    from dooservice_docker import DockerClient
    from dooservice_models import Environment


class OdooAnswers:
    def __init__(self, docker: DockerClient) -> None:
        self.docker = docker
        self.streaks: dict[str, int] = {}

    async def failing(self, environment: Environment, health: str) -> bool:
        """Whether it has failed every probe for the last three minutes. `health` is its
        container's, as just read; a container that is not up is reported as such on its
        own, so only a running one is probed here."""
        key = str(environment.id)
        health = health if self.probed(environment) else ""
        if health not in {"healthy", "unhealthy"} or (health == "healthy" and await self.answers(environment)):
            self.streaks.pop(key, None)
            return False
        self.streaks[key] = self.streaks.get(key, 0) + 1
        return self.streaks[key] >= FAILING_AFTER_PROBES

    @staticmethod
    def probed(environment: Environment) -> bool:
        return (
            environment.mode == EnvironmentMode.PRODUCTION
            and environment.runtime_state == EnvironmentState.RUNNING
            and bool(environment.container_id)
        )

    async def answers(self, environment: Environment) -> bool:
        """A probe that could not run says nothing, and nothing is not a failure."""
        try:
            result = await self.docker.run_command(environment.container_id or "", PROBE_COMMAND)
        except (DockerError, DockerException):
            return True
        status = result.output.strip()
        return not status.isdigit() or 0 < int(status) < FAILED_FROM_STATUS

    async def answering(self, container_id: str) -> bool:
        """Whether its login page answers now. Strict: a probe that cannot run is no answer."""
        try:
            result = await self.docker.run_command(container_id, PROBE_COMMAND)
        except (DockerError, DockerException):
            return False
        status = result.output.strip()
        return status.isdigit() and 0 < int(status) < FAILED_FROM_STATUS

    async def wait(self, container_id: str, seconds: int) -> bool:
        """Whether it answered within that long, asked every few seconds."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if await self.answering(container_id):
                return True
            await asyncio.sleep(ANSWER_POLL_SECONDS)
        return False

    def forget(self, keys: set[str]) -> None:
        for key in set(self.streaks) - keys:
            del self.streaks[key]
