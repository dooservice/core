"""Whether a production Odoo answers, asked of Odoo rather than of its container.

Its healthcheck asks `/web/health`, which keeps passing while Odoo cannot open its
database or load its modules: the container looks healthy and every visitor gets an
error page. The login page needs both, so it is what is asked. Only production is
asked, only while its container is up, and only a run of failures counts.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from docker.errors import DockerException

from dooservice_docker.errors import DockerError
from dooservice_models import EnvironmentMode, EnvironmentState

from .constants import FAILED_FROM_STATUS, FAILING_AFTER_PROBES, PROBE_COMMAND

if TYPE_CHECKING:
    from dooservice_docker import DockerClient
    from dooservice_models import Environment


class OdooAnswers:
    def __init__(self, docker: DockerClient) -> None:
        self.docker = docker
        self.streaks: dict[str, int] = {}

    async def failing(self, environment: Environment) -> bool:
        """Whether it has failed every probe for the last three minutes."""
        key = str(environment.id)
        health = await self.health(environment)
        if health not in {"healthy", "unhealthy"} or (health == "healthy" and await self.answers(environment)):
            self.streaks.pop(key, None)
            return False
        self.streaks[key] = self.streaks.get(key, 0) + 1
        return self.streaks[key] >= FAILING_AFTER_PROBES

    async def health(self, environment: Environment) -> str:
        if (
            environment.mode != EnvironmentMode.PRODUCTION
            or environment.runtime_state != EnvironmentState.RUNNING
            or not environment.container_id
        ):
            return ""
        return await self.docker.health_of(environment.container_id)

    async def answers(self, environment: Environment) -> bool:
        """A probe that could not run says nothing, and nothing is not a failure."""
        try:
            result = await self.docker.run_command(environment.container_id or "", PROBE_COMMAND)
        except (DockerError, DockerException):
            return True
        status = result.output.strip()
        return not status.isdigit() or 0 < int(status) < FAILED_FROM_STATUS

    def forget(self, keys: set[str]) -> None:
        for key in set(self.streaks) - keys:
            del self.streaks[key]
