"""The test copy of a production database: `<db>_test`, neutralised, reused while it is fresh.

Made with pg_dump piped into psql inside the Postgres container, so nothing leaves it; then
outgoing mail, incoming mail, scheduled tasks and payment providers are switched off, so a
rehearsal sends nothing, runs nothing on its own and charges nobody. The pooler serves it
to the environment's own role, which is what the bridge connects as. A copy older than
`TEST_COPY_MAX_AGE_SECONDS`, or one a plan was applied to, is made again.
"""

from __future__ import annotations

from datetime import UTC, datetime

from dooservice_docker import DockerClient
from dooservice_models import POSTGRES_CONTAINER_NAME, POSTGRES_SUPERUSER, Environment

from ..bootstrap.pgdog import PgDogConfig
from ..bootstrap.postgres import PostgresProvisioning
from .constants import NEUTRALISE_STATEMENTS, TEST_COPY_MAX_AGE_SECONDS, TEST_COPY_SUFFIX
from .errors import CopyNotMadeError
from .store import BusinessStore


class TestCopy:
    def __init__(
        self, docker: DockerClient, postgres: PostgresProvisioning, pgdog: PgDogConfig, store: BusinessStore
    ) -> None:
        self.docker = docker
        self.postgres = postgres
        self.pgdog = pgdog
        self.store = store

    @staticmethod
    def name(environment: Environment) -> str:
        return f"{environment.config.pg_db_name}{TEST_COPY_SUFFIX}"

    def fresh(self, environment: Environment, now: datetime | None = None) -> str:
        """When the copy that exists was made, or nothing when there is none fresh enough."""
        record = self.store.read(self.store.test_copy)
        if record.get("database") != self.name(environment) or not record.get("copy_at"):
            return ""
        made = datetime.fromisoformat(str(record["copy_at"]))
        age = ((now or datetime.now(UTC)) - made).total_seconds()
        return str(record["copy_at"]) if age < TEST_COPY_MAX_AGE_SECONDS else ""

    def forget(self) -> None:
        """A plan was applied to the copy: the next rehearsal starts from production again."""
        self.store.test_copy.unlink(missing_ok=True)

    async def ensure(self, environment: Environment, refresh: bool = False) -> str:
        found = "" if refresh else self.fresh(environment)
        return found or await self.make(environment)

    async def psql(self, database: str, statement: str) -> bool:
        command = ["psql", "--no-psqlrc", "-q", "-v", "ON_ERROR_STOP=1", "-U", POSTGRES_SUPERUSER, "-d", database]
        result = await self.docker.run_command(POSTGRES_CONTAINER_NAME, [*command, "-c", statement])
        return result.exit_code == 0

    async def make(self, environment: Environment) -> str:
        source, copy = environment.config.pg_db_name, self.name(environment)
        await self.postgres.drop_database(copy)
        await self.postgres.sql(f"CREATE DATABASE {copy} OWNER {environment.config.pg_db_user}")
        pipeline = f"pg_dump -U {POSTGRES_SUPERUSER} {source} | psql -U {POSTGRES_SUPERUSER} -q -d {copy}"
        result = await self.docker.run_command(POSTGRES_CONTAINER_NAME, ["sh", "-c", pipeline])
        if result.exit_code != 0:
            await self.postgres.drop_database(copy)
            raise CopyNotMadeError(copy, result.output.strip()[-500:])
        for statement in NEUTRALISE_STATEMENTS:
            await self.psql(copy, statement)
        await self.pgdog.add_database(copy, environment.config.pg_db_user, environment.config.pg_db_password)
        copy_at = datetime.now(UTC).isoformat(timespec="seconds")
        self.store.write(self.store.test_copy, {"database": copy, "copy_at": copy_at, "source": source})
        return copy_at
