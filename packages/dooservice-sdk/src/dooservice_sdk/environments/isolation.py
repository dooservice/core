"""Every environment's database closed to the other environments' roles, when the agent starts.

New databases are closed as they are made. This brings in the ones made before that.
"""

from __future__ import annotations

import logging

from dooservice_db_agent import EnvironmentRepository
from dooservice_models import LifecycleState

from ..bootstrap.postgres import PostgresProvisioning

log = logging.getLogger(__name__)


class DatabaseIsolation:
    def __init__(self, postgres: PostgresProvisioning) -> None:
        self.postgres = postgres

    async def run(self) -> int:
        """How many databases it went through; one that fails never stops the others."""
        closed = 0
        for environment in await EnvironmentRepository.list_all():
            config = environment.config
            if environment.lifecycle_state != LifecycleState.ACTIVE or not config.pg_db_name or not config.pg_db_user:
                continue
            try:
                await self.postgres.isolate(config.pg_db_name, config.pg_db_user)
                closed += 1
            except Exception:
                log.warning("Could not close the database of %s to other roles", environment.name, exc_info=True)
        return closed
