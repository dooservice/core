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
import secrets
import shlex

from dooservice_docker import DockerClient
from dooservice_models import (
    ODOO_BACKUPS_DIR,
    POSTGRES_CONTAINER_NAME,
    POSTGRES_IMAGE,
    POSTGRES_PORT,
    POSTGRES_SUPERUSER,
    Environment,
    ExecResult,
)

from ...platform.pins import ImagePins
from .constants import (
    DUMP_COMPRESSION,
    NEW_IDENTITY,
    PLAIN_DATABASE,
    PRIVILEGED_EXTENSIONS,
    REPLACED_PREFIX,
    RESTORE_JOBS,
    RESTORING_PREFIX,
)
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
        inside = shlex.quote(ContainerTools.inside(dump))
        asked = f"pg_restore -l {inside} | sed -n 's/.* EXTENSION - \\([a-z0-9_]*\\).*/\\1/p'"
        prepared = await self.prepared(environment, dump.parent, asked)
        if prepared.exit_code != 0:
            return prepared
        name = shlex.quote(f"{RESTORING_PREFIX}{environment.id.hex}")
        workers = environment.config.base_workers + environment.config.extra_workers
        jobs = max(1, min(RESTORE_JOBS, workers))
        foreign = "|".join(PRIVILEGED_EXTENSIONS)
        script = (
            f"set -e; pg_restore -l {inside} | grep -vE 'COMMENT - EXTENSION ({foreign})' > /tmp/wanted.list; "
            f"pg_restore --no-owner --no-privileges --jobs={jobs} -L /tmp/wanted.list --dbname={name} {inside}"
        )
        if copy:
            script += f"; psql -q -v ON_ERROR_STOP=1 -d {name} -c {shlex.quote(NEW_IDENTITY)}"
        result = await self.run(environment, dump.parent, script, self.direct(environment))
        if result.exit_code != 0:
            await self.discard(environment, dump.parent)
        return result

    async def stage_plain(self, environment: Environment, sql: Path) -> ExecResult:
        """The same from the SQL script of an Odoo zip. Like Odoo's own restore it goes past
        statements that fail, so what decides is whether Odoo's tables came back. `\\restrict`
        keeps a script from running commands in this container."""
        inside = shlex.quote(ContainerTools.inside(sql))
        asked = f"sed -n 's/^CREATE EXTENSION \\(IF NOT EXISTS \\)\\{{0,1\\}}\\([a-z0-9_]*\\).*/\\2/p' {inside}"
        prepared = await self.prepared(environment, sql.parent, asked)
        if prepared.exit_code != 0:
            return prepared
        name = shlex.quote(f"{RESTORING_PREFIX}{environment.id.hex}")
        guard = shlex.quote(f"\\restrict {secrets.token_hex()}")
        check = shlex.quote("SELECT to_regclass('public.res_users') IS NOT NULL")
        script = (
            f"psql -q -d {name} -c {guard} -f {inside} > /dev/null 2> /tmp/errors.txt; "
            f'if [ "$(psql -d {name} -tAc {check})" != t ]; then tail -n 5 /tmp/errors.txt; exit 1; fi'
        )
        result = await self.run(environment, sql.parent, script, self.direct(environment))
        if result.exit_code != 0:
            await self.discard(environment, sql.parent)
        return result

    async def prepared(self, environment: Environment, folder: Path, asked: str) -> ExecResult:
        """The empty database to restore into, with the extensions the backup needs from a superuser."""
        name = f"{RESTORING_PREFIX}{environment.id.hex}"
        quoted = shlex.quote(name)
        script = f"set -e; dropdb --if-exists --force {quoted}; createdb {PLAIN_DATABASE} {quoted}; {asked}"
        result = await self.run(environment, folder, script, self.direct(environment))
        if result.exit_code != 0:
            await self.discard(environment, folder)
            return result
        for extension in sorted(set(result.output.split()) & set(PRIVILEGED_EXTENSIONS)):
            created = await self.docker.run_command(
                POSTGRES_CONTAINER_NAME,
                [
                    "psql",
                    "-U",
                    POSTGRES_SUPERUSER,
                    "-d",
                    name,
                    "-v",
                    "ON_ERROR_STOP=1",
                    "-qc",
                    f"CREATE EXTENSION IF NOT EXISTS {extension}",
                ],
            )
            if created.exit_code != 0:
                await self.discard(environment, folder)
                return created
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
        closed = f'REVOKE CONNECT ON DATABASE "{real}" FROM PUBLIC'
        psql = "psql -q -v ON_ERROR_STOP=1 -d postgres"
        script = (
            f"set -e; dropdb --if-exists --force {replaced}; "
            f'if [ "$(psql -d postgres -tAc {shlex.quote(exists)})" = 1 ]; then '
            f"{psql} -o /dev/null -c {shlex.quote(leave)}; "
            f"{psql} -1 -c {shlex.quote(aside)} -c {shlex.quote(into)}; "
            f"else {psql} -c {shlex.quote(into)}; fi; "
            f"{psql} -c {shlex.quote(closed)}; "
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
