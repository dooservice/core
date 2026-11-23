from __future__ import annotations

import hashlib
import json
import logging

from docker.errors import NotFound

from dooservice_docker import DockerClient
from dooservice_models import (
    DOOSERVICE_NETWORK_NAME,
    POSTGRES_CONTAINER_NAME,
    POSTGRES_DATA_DIR,
    POSTGRES_IMAGE,
    POSTGRES_SUPERUSER,
    POSTGRES_VOLUME_NAME,
    ContainerSpec,
    ContainerState,
    Healthcheck,
    RestartPolicy,
)
from dooservice_models.constants import CONTAINER_LOG_OPTIONS, SPEC_LABEL

from ..config import PostgresSettings
from ..platform.pins import ImagePins
from .constants import (
    FINGERPRINT_LENGTH,
    MIN_MAX_CONNECTIONS,
    OBSERVABILITY,
    POSTGRES_OOM_SCORE_ADJ,
    POSTGRES_SHM_SIZE,
    ROLE_TEMP_FILE_LIMIT,
    TEMPLATE_EXTENSIONS,
)
from .postgres_sizing import PostgresSizing
from .service_status import ServiceStatus

log = logging.getLogger(__name__)


class SharedPostgresService:
    def __init__(
        self,
        docker: DockerClient,
        settings: PostgresSettings,
        network_name: str = DOOSERVICE_NETWORK_NAME,
        pins: ImagePins | None = None,
    ) -> None:
        self.docker = docker
        self.settings = settings
        self.network_name = network_name
        self.pins = pins or ImagePins()

    def pg_args(self) -> list[str]:
        pg = self.settings
        params: dict[str, str] = {
            "max_connections": str(self.max_connections),
            "superuser_reserved_connections": str(pg.superuser_reserved_connections),
            **PostgresSizing(self.max_connections).settings(),
            "autovacuum_work_mem": pg.autovacuum_work_mem,
            "random_page_cost": pg.random_page_cost,
            "effective_io_concurrency": str(pg.effective_io_concurrency),
            "wal_compression": pg.wal_compression,
            "checkpoint_completion_target": pg.checkpoint_completion_target,
            "max_wal_size": pg.max_wal_size,
            "min_wal_size": pg.min_wal_size,
            "autovacuum_max_workers": str(pg.autovacuum_max_workers),
            "autovacuum_naptime": pg.autovacuum_naptime,
            "autovacuum_vacuum_scale_factor": pg.autovacuum_vacuum_scale_factor,
            "tcp_keepalives_idle": str(pg.tcp_keepalives_idle),
            "tcp_keepalives_interval": str(pg.tcp_keepalives_interval),
            "tcp_keepalives_count": str(pg.tcp_keepalives_count),
            "idle_in_transaction_session_timeout": pg.idle_in_transaction_session_timeout,
            "idle_session_timeout": pg.idle_session_timeout,
            "statement_timeout": pg.statement_timeout,
            "password_encryption": "md5",
            **OBSERVABILITY,
        }
        args = ["postgres"]
        for key, value in params.items():
            args += ["-c", f"{key}={value}"]
        return args

    @property
    def max_connections(self) -> int:
        """Never below what the pools of a full server add up to: a server set up when the
        pools were smaller may still say 300 in its own configuration."""
        return max(self.settings.max_connections, MIN_MAX_CONNECTIONS)

    def build_spec(self) -> ContainerSpec:
        return ContainerSpec(
            image=self.pins.infrastructure("postgres", POSTGRES_IMAGE),
            name=POSTGRES_CONTAINER_NAME,
            env={
                "POSTGRES_USER": POSTGRES_SUPERUSER,
                "POSTGRES_PASSWORD": self.settings.superuser_password,
                "POSTGRES_DB": "postgres",
            },
            command=self.pg_args(),
            volumes={POSTGRES_VOLUME_NAME: POSTGRES_DATA_DIR},
            network=self.network_name,
            healthcheck=Healthcheck(
                test=["CMD-SHELL", f"pg_isready -U {POSTGRES_SUPERUSER} -d postgres"],
                interval_seconds=2,
                timeout_seconds=2,
                retries=15,
                start_period_seconds=3,
            ),
            restart_policy=RestartPolicy.UNLESS_STOPPED,
            labels={SPEC_LABEL: self.fingerprint()},
            shm_size=POSTGRES_SHM_SIZE,
            oom_score_adj=POSTGRES_OOM_SCORE_ADJ,
            log_options=dict(CONTAINER_LOG_OPTIONS),
        )

    def fingerprint(self) -> str:
        """What the container is made with, short: a container made otherwise is replaced in
        the server's maintenance window, since PostgreSQL reads its settings when it starts."""
        made = json.dumps([self.pg_args(), POSTGRES_SHM_SIZE, POSTGRES_OOM_SCORE_ADJ, CONTAINER_LOG_OPTIONS])
        return hashlib.sha256(made.encode()).hexdigest()[:FINGERPRINT_LENGTH]

    async def ensure_extensions(self) -> None:
        """`pg_stat_statements` where the platform reads it, and the extensions every new
        database starts with. Asked again whenever the container is made: nothing changes
        when they are there already."""
        statements = [("postgres", "CREATE EXTENSION IF NOT EXISTS pg_stat_statements")]
        statements += [("template1", f"CREATE EXTENSION IF NOT EXISTS {name}") for name in TEMPLATE_EXTENSIONS]
        for database, statement in statements:
            result = await self.docker.run_command(
                POSTGRES_CONTAINER_NAME, ["psql", "-U", POSTGRES_SUPERUSER, "-d", database, "-qc", statement]
            )
            if result.exit_code != 0:
                log.warning("PostgreSQL did not take %r in %s: %s", statement, database, result.output.strip())

    async def ensure_running(self) -> None:
        await self.docker.ensure_network(self.network_name)
        try:
            info = await self.docker.inspect_container(POSTGRES_CONTAINER_NAME)
        except NotFound:
            spec = self.build_spec()
            await self.docker.ensure_image(spec.image)
            container_id = await self.docker.create_container(spec)
            await self.docker.start_container(container_id)
            return
        if info.state != ContainerState.RUNNING:
            await self.docker.start_container(POSTGRES_CONTAINER_NAME)

    async def stop(self) -> None:
        await self.docker.stop_container(POSTGRES_CONTAINER_NAME)

    async def destroy(self) -> None:
        await self.docker.remove_container(POSTGRES_CONTAINER_NAME, force=True)

    async def status(self) -> ServiceStatus:
        try:
            info = await self.docker.inspect_container(POSTGRES_CONTAINER_NAME)
        except NotFound:
            return ServiceStatus(name="postgres", running=False)
        return ServiceStatus(name="postgres", running=info.state == ContainerState.RUNNING, container_id=info.id)


class PostgresProvisioning:
    def __init__(self, docker: DockerClient) -> None:
        self.docker = docker

    async def provision_environment(self, role: str, password: str) -> None:
        await self.sql(f"CREATE ROLE {role} WITH LOGIN CREATEDB PASSWORD '{password}'")

    async def isolate(self, database: str, role: str) -> None:
        """Only its own role may connect to a database, with whoever was granted it by name.
        PostgreSQL lets every role connect to every database unless told otherwise."""
        if not await self.rows(f"SELECT 1 FROM pg_database WHERE datname = '{database}'"):
            return
        await self.sql(f'GRANT CONNECT ON DATABASE "{database}" TO "{role}"')
        await self.sql(f'REVOKE CONNECT ON DATABASE "{database}" FROM PUBLIC')
        await self.sql(f"ALTER ROLE \"{role}\" SET temp_file_limit = '{ROLE_TEMP_FILE_LIMIT}'")

    async def deprovision_environment(self, database: str, role: str) -> None:
        await self.sql(
            f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            f"WHERE datname = '{database}' AND pid <> pg_backend_pid()"
        )
        await self.sql(f"DROP DATABASE IF EXISTS {database}")
        await self.drop_role(role)

    async def drop_role(self, role: str) -> None:
        """Permissions it was given in other databases are let go first: they stopped the role
        from dropping and left a deleted project half removed. Anything it owns elsewhere is
        not ours to remove, so the drop then fails and says so."""
        query = (
            "SELECT DISTINCT d.datname FROM pg_shdepend s JOIN pg_database d ON d.oid = s.dbid "
            "JOIN pg_roles r ON r.oid = s.refobjid "
            f"WHERE r.rolname = '{role}' AND s.deptype = 'a' AND NOT EXISTS ("
            "SELECT 1 FROM pg_shdepend o WHERE o.refobjid = s.refobjid AND o.dbid = s.dbid AND o.deptype = 'o')"
        )
        for (database,) in await self.rows(query):
            await self.sql(f'DROP OWNED BY "{role}"', database)
        await self.sql(f"DROP ROLE IF EXISTS {role}")

    async def drop_database(self, database: str) -> None:
        await self.sql(
            f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            f"WHERE datname = '{database}' AND pid <> pg_backend_pid()"
        )
        await self.sql(f"DROP DATABASE IF EXISTS {database}")

    async def rows(self, query: str, database: str = "postgres") -> list[list[str]]:
        """A query's rows, each a list of its columns as text."""
        result = await self.docker.run_command(
            POSTGRES_CONTAINER_NAME,
            [
                "psql",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                POSTGRES_SUPERUSER,
                "-d",
                database,
                "-At",
                "-F",
                "|",
                "-c",
                query,
            ],
        )
        if result.exit_code != 0:
            raise RuntimeError(f"psql error in {POSTGRES_CONTAINER_NAME}: {result.output.strip()}")
        return [line.split("|") for line in result.output.splitlines() if line]

    async def set_superuser_password(self, password: str) -> None:
        """Make the superuser's own password the configured one.

        The role's password is whatever the data volume was created with, and the
        configuration can say something else: a server installed by hand, or one whose
        configuration never named one and now gets its own. Set through the container's
        local socket, where no password is asked, so it works whichever one is in force.
        """
        quoted = password.replace("'", "''")
        await self.sql(f"ALTER ROLE {POSTGRES_SUPERUSER} PASSWORD '{quoted}'")

    async def sql(self, statement: str, database: str = "postgres") -> None:
        result = await self.docker.run_command(
            POSTGRES_CONTAINER_NAME,
            ["psql", "-v", "ON_ERROR_STOP=1", "-U", POSTGRES_SUPERUSER, "-d", database, "-c", statement],
        )
        if result.exit_code != 0:
            raise RuntimeError(f"psql error in {POSTGRES_CONTAINER_NAME}: {result.output.strip()}")
