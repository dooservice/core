"""An instance that stopped answering is restarted by the agent, a few times at most.

Docker restarts a container whose process dies, never one that runs and answers nothing:
an Odoo stuck on its database, or a container Docker left stopped while it should run.
The agent restarts it, waiting longer before each next try, and gives up after a few in
an hour, leaving the alert to say so: restarting a broken instance forever hides it.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from docker.errors import DockerException

from dooservice_docker.errors import DockerError

from .constants import HOUR_SECONDS, REVIVAL_BACKOFF_SECONDS, REVIVALS_PER_HOUR

if TYPE_CHECKING:
    from dooservice_docker import DockerClient
    from dooservice_models import Environment

log = logging.getLogger(__name__)


class Revival:
    def __init__(self, docker: DockerClient) -> None:
        self.docker = docker
        self.tries: dict[str, list[float]] = {}

    async def revive(self, environment: Environment, stopped: bool) -> bool:
        """Whether it was restarted now; `stopped` is a container Docker has not running."""
        key = str(environment.id)
        now = time.monotonic()
        recent = [moment for moment in self.tries.get(key, []) if now - moment < HOUR_SECONDS]
        self.tries[key] = recent
        if len(recent) >= REVIVALS_PER_HOUR:
            return False
        if recent and now - recent[-1] < REVIVAL_BACKOFF_SECONDS * 2 ** (len(recent) - 1):
            return False
        container = environment.container_id or ""
        try:
            if stopped:
                await self.docker.start_container(container)
            else:
                await self.docker.restart_container(container)
        except (DockerError, DockerException):
            log.warning("could not restart %s, which stopped answering", environment.name, exc_info=True)
            return False
        recent.append(now)
        log.warning("restarted %s, which stopped answering (%d this hour)", environment.name, len(recent))
        return True

    def this_hour(self, key: str) -> int:
        now = time.monotonic()
        return sum(1 for moment in self.tries.get(key, []) if now - moment < HOUR_SECONDS)

    def forget(self, keys: set[str]) -> None:
        for key in set(self.tries) - keys:
            del self.tries[key]
