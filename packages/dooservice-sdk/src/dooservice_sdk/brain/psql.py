"""Questions to a production database that cannot change it.

Asked through `psql` in the Postgres container, as the size and health reports already
are, in a session that is read only before the first question and has taken the brain's
reading role: whatever a query says, the database refuses to write, and refuses any
column that role was not granted. Every answer comes back as one JSON document.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from dooservice_models import POSTGRES_CONTAINER_NAME, POSTGRES_SUPERUSER

from .constants import BRAIN_READER_ROLE, READ_ONLY_SESSION
from .errors import ReadOnlyQueryError

if TYPE_CHECKING:
    from dooservice_docker import DockerClient


class ReadOnlyPsql:
    def __init__(self, docker: DockerClient, database: str) -> None:
        self.docker = docker
        self.database = database

    @staticmethod
    def as_json(sql: str) -> str:
        return f"SELECT coalesce(json_agg(row_to_json(t)), '[]'::json) FROM ({sql}) t"

    async def rows(self, sql: str) -> list[dict]:
        command = [
            "psql",
            "--no-psqlrc",
            "-q",
            "-tA",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            POSTGRES_SUPERUSER,
            "-d",
            self.database,
            "-c",
            READ_ONLY_SESSION,
            "-c",
            f"SET ROLE {BRAIN_READER_ROLE}",
            "-c",
            self.as_json(sql),
        ]
        result = await self.docker.run_command(POSTGRES_CONTAINER_NAME, command)
        if result.exit_code != 0:
            raise ReadOnlyQueryError(result.output.strip() or f"psql exited {result.exit_code}")
        try:
            answer = json.loads(result.output.strip() or "[]")
        except ValueError as error:
            raise ReadOnlyQueryError(f"psql answered something that is not JSON: {error}") from error
        return [row for row in answer if isinstance(row, dict)] if isinstance(answer, list) else []

    async def first(self, *variants: str) -> list[dict]:
        """The rows of the first variant this Odoo version understands."""
        failure: ReadOnlyQueryError | None = None
        for sql in variants:
            try:
                return await self.rows(sql)
            except ReadOnlyQueryError as error:
                failure = error
        raise failure or ReadOnlyQueryError("no query to run")
