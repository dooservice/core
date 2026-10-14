"""The database role the brain reads production as, which sees only the columns it asks for.

The queries already name every column they read; this makes the database say the same.
The role cannot log in: the session that reads production opens as the superuser and
takes this role before the first question, so a column nobody granted here, a customer's
name, a price or a password, is refused by Postgres itself. The grants are made again
before each reading, because a module installed since then may have brought a table.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from dooservice_models import POSTGRES_CONTAINER_NAME, POSTGRES_SUPERUSER

from .constants import BRAIN_READER_ROLE, READABLE_COLUMNS
from .errors import ReadOnlyQueryError

if TYPE_CHECKING:
    from dooservice_docker import DockerClient


class BrainReadRole:
    def __init__(self, docker: DockerClient, database: str) -> None:
        self.docker = docker
        self.database = database

    @staticmethod
    def statement() -> str:
        """One block: the role if it is missing, and SELECT on each wanted column that exists."""
        wanted = json.dumps(READABLE_COLUMNS).replace("'", "''")
        return (
            "DO $$ DECLARE t text; c text; BEGIN "
            f"IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{BRAIN_READER_ROLE}') "
            f"THEN CREATE ROLE {BRAIN_READER_ROLE} NOLOGIN; END IF; "
            f"GRANT USAGE ON SCHEMA public TO {BRAIN_READER_ROLE}; "
            f"FOR t, c IN SELECT key, jsonb_array_elements_text(value) FROM jsonb_each('{wanted}'::jsonb) LOOP "
            "IF EXISTS (SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = t AND column_name = c) THEN "
            f"EXECUTE format('GRANT SELECT (%I) ON public.%I TO {BRAIN_READER_ROLE}', c, t); "
            "END IF; END LOOP; END $$"
        )

    async def grant(self) -> None:
        command = ["psql", "--no-psqlrc", "-q", "-v", "ON_ERROR_STOP=1", "-U", POSTGRES_SUPERUSER]
        result = await self.docker.run_command(
            POSTGRES_CONTAINER_NAME, [*command, "-d", self.database, "-c", self.statement()]
        )
        if result.exit_code != 0:
            raise ReadOnlyQueryError(f"the brain's reading role could not be granted: {result.output.strip()}")
