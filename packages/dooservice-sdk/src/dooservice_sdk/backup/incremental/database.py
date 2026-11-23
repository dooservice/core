"""Dumping and loading an environment's database with the platform's own PostgreSQL tools.

The platform's PostgreSQL is 16 and so are these tools. The ones inside the Odoo images
are newer, and a newer `pg_restore` sets `transaction_timeout`, which 16 does not have:
every restore would end in an error. A dump goes through the pooler, as the environment
itself does. A restore talks to PostgreSQL directly, because the pooler only knows the
environment's own database and a restore loads into another one first. The dump is a file
of the backups folder the container mounts.
"""

from __future__ import annotations

from pathlib import Path
import shlex

from dooservice_docker import DockerClient
from dooservice_models import (
    ODOO_BACKUPS_DIR,
    POSTGRES_CONTAINER_NAME,
    POSTGRES_IMAGE,
    POSTGRES_PORT,
    Environment,
    ExecResult,
)

from ...platform.pins import ImagePins
from .constants import DUMP_COMPRESSION, NEW_IDENTITY, PLAIN_DATABASE, REPLACED_PREFIX, RESTORE_JOBS, RESTORING_PREFIX
from .tools import ContainerTools


class PostgresTools:
    def __init__(self, docker: DockerClient, pins: ImagePins) -> None:
        self.docker = docker
        self.pins = pins

    @staticmethod
    def connection(environment: Environment) -> dict[str, str]:
        config = environment.config
        return {
            "PGHOST": config.pg_db_host,
            "PGPORT": str(config.pg_db_port),
            "PGUSER": config.pg_db_user,
            "PGPASSWORD": config.pg_db_password,
        }

    @classmethod
    def direct(cls, environment: Environment) -> dict[str, str]:
        return cls.connection(environment) | {"PGHOST": POSTGRES_CONTAINER_NAME, "PGPORT": str(POSTGRES_PORT)}

    async def run(
        self, environment: Environment, folder: Path, script: str, connection: dict[str, str] | None = None
    ) -> ExecResult:
        return await self.docker.run_ephemeral(
            image=self.pins.infrastructure("postgres", POSTGRES_IMAGE),
            command=["sh", "-c", script],
            env=connection or self.connection(environment),
            network=ContainerTools.network(),
            volumes={str(folder): ODOO_BACKUPS_DIR},
        )

    async def dump(self, environment: Environment, dump: Path) -> ExecResult:
        script = shlex.join(
            [
                "pg_dump",
                "--format=custom",
                "--no-owner",
                f"--compress={DUMP_COMPRESSION}",
                f"--file={ContainerTools.inside(dump)}",
                environment.config.pg_db_name,
            ]
        )
        return await self.run(environment, dump.parent, script)

    async def load(self, environment: Environment, dump: Path, *, copy: bool) -> ExecResult:
        """Restore the dump and put it in the database's place, or leave the database as it was."""
        staged = await self.stage(environment, dump, copy=copy)
        return staged if staged.exit_code != 0 else await self.swap(environment, dump.parent)

    async def stage(self, environment: Environment, dump: Path, *, copy: bool) -> ExecResult:
        """Restore into a database beside the real one, which nothing here touches. A copy gets
        an identity of its own, as Odoo gives one to every database it duplicates."""
        name = shlex.quote(f"{RESTORING_PREFIX}{environment.id.hex}")
        workers = environment.config.base_workers + environment.config.extra_workers
        jobs = max(1, min(RESTORE_JOBS, workers))
        script = (
            f"set -e; dropdb --if-exists --force {name}; createdb {PLAIN_DATABASE} {name}; "
            f"pg_restore --no-owner --jobs={jobs} --dbname={name} {shlex.quote(ContainerTools.inside(dump))}"
        )
        if copy:
            script += f"; psql -q -v ON_ERROR_STOP=1 -d {name} -c {shlex.quote(NEW_IDENTITY)}"
        result = await self.run(environment, dump.parent, script, self.direct(environment))
        if result.exit_code != 0:
            await self.discard(environment, dump.parent)
        return result

    async def swap(self, environment: Environment, folder: Path) -> ExecResult:
        """The restored database takes the real one's name, both renames in one transaction."""
        real = environment.config.pg_db_name
        staged = f"{RESTORING_PREFIX}{environment.id.hex}"
        replaced = f"{REPLACED_PREFIX}{environment.id.hex}"
        leave = f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '{real}'"
        exists = f"SELECT 1 FROM pg_database WHERE datname = '{real}'"
        aside = f'ALTER DATABASE "{real}" RENAME TO "{replaced}"'
        into = f'ALTER DATABASE "{staged}" RENAME TO "{real}"'
        psql = "psql -q -v ON_ERROR_STOP=1 -d postgres"
        script = (
            f"set -e; dropdb --if-exists --force {replaced}; "
            f'if [ "$(psql -d postgres -tAc {shlex.quote(exists)})" = 1 ]; then '
            f"{psql} -o /dev/null -c {shlex.quote(leave)}; "
            f"{psql} -1 -c {shlex.quote(aside)} -c {shlex.quote(into)}; "
            f"else {psql} -c {shlex.quote(into)}; fi; "
            f"dropdb --if-exists --force {replaced} || true"
        )
        result = await self.run(environment, folder, script, self.direct(environment))
        if result.exit_code != 0:
            await self.discard(environment, folder)
        return result

    async def discard(self, environment: Environment, folder: Path) -> None:
        name = shlex.quote(f"{RESTORING_PREFIX}{environment.id.hex}")
        await self.run(environment, folder, f"dropdb --if-exists --force {name}", self.direct(environment))

    async def plain(self, environment: Environment, dump: Path, sql: Path) -> ExecResult:
        """The dump as the SQL script Odoo's own zip carries."""
        script = shlex.join(
            ["pg_restore", "--no-owner", f"--file={ContainerTools.inside(sql)}", ContainerTools.inside(dump)]
        )
        return await self.run(environment, dump.parent, script)
