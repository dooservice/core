"""Dumping and loading an environment's database with the platform's own PostgreSQL tools.

The platform's PostgreSQL is 16 and so are these tools. The ones inside the Odoo images
are newer, and a newer `pg_restore` sets `transaction_timeout`, which 16 does not have:
every restore would end in an error. Both sides go through the pooler, as the
environment itself does. The dump is a file of the backups folder the container mounts.
"""

from __future__ import annotations

from pathlib import Path
import shlex

from dooservice_docker import DockerClient
from dooservice_models import ODOO_BACKUPS_DIR, POSTGRES_IMAGE, Environment, ExecResult

from ...platform.pins import ImagePins
from .constants import DUMP_COMPRESSION, NEW_IDENTITY, PLAIN_DATABASE, RESTORE_JOBS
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

    async def run(self, environment: Environment, folder: Path, script: str) -> ExecResult:
        return await self.docker.run_ephemeral(
            image=self.pins.infrastructure("postgres", POSTGRES_IMAGE),
            command=["sh", "-c", script],
            env=self.connection(environment),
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
        """Drop the database, create it empty and restore the dump into it. A copy gets
        an identity of its own, as Odoo gives one to every database it duplicates."""
        name = shlex.quote(environment.config.pg_db_name)
        workers = environment.config.base_workers + environment.config.extra_workers
        jobs = max(1, min(RESTORE_JOBS, workers))
        script = (
            f"set -e; dropdb --if-exists --force {name}; createdb {PLAIN_DATABASE} {name}; "
            f"pg_restore --no-owner --jobs={jobs} --dbname={name} {shlex.quote(ContainerTools.inside(dump))}"
        )
        if copy:
            script += f"; psql -q -d {name} -c {shlex.quote(NEW_IDENTITY)}"
        return await self.run(environment, dump.parent, script)

    async def plain(self, environment: Environment, dump: Path, sql: Path) -> ExecResult:
        """The dump as the SQL script Odoo's own zip carries."""
        script = shlex.join(
            ["pg_restore", "--no-owner", f"--file={ContainerTools.inside(sql)}", ContainerTools.inside(dump)]
        )
        return await self.run(environment, dump.parent, script)
