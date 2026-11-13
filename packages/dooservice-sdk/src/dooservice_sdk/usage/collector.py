"""What each environment on this server is consuming.

This is what the platform bills from, so it is measured here and reported, never
asked for. An orchestrator that queried a server for its usage would learn nothing
about a machine that is switched off, and everything about one that is not — exactly
backwards, since a stopped server's data is still occupying disk.

Sizes cost real work to obtain: a `du` over a filestore walks every file, and
`pg_database_size` is cheap but goes through a container exec. Measuring both on
every heartbeat would mean walking the disk once a minute forever, so they are
measured on a slow cycle and repeated in between. Each reading says when it was
taken, so the far end can tell a fresh number from a repeated one.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import logging
import time
from typing import TYPE_CHECKING

from dooservice_transport.protocol.messages import EnvironmentUsage

from dooservice_db_agent.repositories import BackupRepository, EnvironmentRepository, FilestoreBlobRepository
from dooservice_models import POSTGRES_CONTAINER_NAME, POSTGRES_SUPERUSER, EnvironmentState, StorageType
from dooservice_models.constants import ODOO_DATA_DIR

from .answers import OdooAnswers
from .constants import MEASUREMENT_TTL_SECONDS, SHARED_CONTAINERS
from .load import ContainerLoad, LoadMeter

if TYPE_CHECKING:
    from dooservice_docker import DockerClient
    from dooservice_models import Environment

log = logging.getLogger(__name__)


class SlowGauge:
    """A measurement kept until it goes stale.

    Holding the previous value rather than reporting nothing matters: a filestore
    that could not be measured this minute has not become empty, and reporting zero
    would bill the customer for nothing and then bill them again when it reappears.
    """

    def __init__(self, ttl_seconds: int = MEASUREMENT_TTL_SECONDS) -> None:
        self.ttl = ttl_seconds
        self.values: dict[str, tuple[int, float]] = {}

    def stale(self, key: str) -> bool:
        cached = self.values.get(key)
        return cached is None or (time.monotonic() - cached[1]) >= self.ttl

    def put(self, key: str, value: int) -> None:
        self.values[key] = (value, time.monotonic())

    def get(self, key: str) -> int:
        cached = self.values.get(key)
        return cached[0] if cached else 0

    def measured_at(self, key: str) -> str:
        """When this reading was taken, in wall-clock terms the far end can use."""
        cached = self.values.get(key)
        if cached is None:
            return ""
        age = time.monotonic() - cached[1]
        return (datetime.now(UTC) - timedelta(seconds=age)).isoformat()

    def forget(self, keys: set[str]) -> None:
        """Drops readings for environments that no longer exist, so a long-lived
        agent does not accumulate a row per environment it has ever hosted."""
        for key in list(self.values):
            if key.split(":", 1)[0] not in keys:
                del self.values[key]


class UsageCollector:
    def __init__(self, docker: DockerClient, ttl_seconds: int = MEASUREMENT_TTL_SECONDS) -> None:
        self.docker = docker
        self.gauge = SlowGauge(ttl_seconds)
        self.answers = OdooAnswers(docker)
        self.load = LoadMeter()

    async def collect(self) -> list[EnvironmentUsage]:
        environments = await EnvironmentRepository.list_all()
        self.gauge.forget({str(environment.id) for environment in environments})
        self.answers.forget({str(environment.id) for environment in environments})

        usage: list[EnvironmentUsage] = []
        for environment in environments:
            try:
                usage.append(await self.measure(environment))
            except Exception:
                log.exception("Failed to measure usage for environment %s", environment.id)
        self.load.end_round()
        return usage

    async def infrastructure(self) -> dict[str, str]:
        """Each shared container's health, or its state when it has no healthcheck; empty
        when it is not there."""
        return {name: await self.docker.health_of(container) for name, container in SHARED_CONTAINERS.items()}

    async def measure(self, environment: Environment) -> EnvironmentUsage:
        key = str(environment.id)
        if self.gauge.stale(f"{key}:db"):
            self.gauge.put(f"{key}:db", await self.database_bytes(environment))
            self.gauge.put(f"{key}:fs", await self.filestore_bytes(environment))

        backups = await BackupRepository.bytes_by_storage(environment.id)
        kept_files = await FilestoreBlobRepository.weight(environment.id)
        vitals = await self.docker.vitals_of(environment.container_id) if environment.container_id else None
        load = self.load.read(vitals.id) if vitals is not None and vitals.status == "running" else ContainerLoad()
        health = (vitals.health or vitals.status) if vitals is not None else ""

        return EnvironmentUsage(
            environment_id=key,
            environment_name=environment.name,
            project_id=str(environment.project_id),
            mode=str(environment.mode),
            runtime_state=str(environment.runtime_state),
            workers=(
                environment.config.base_workers + environment.config.extra_workers
                if environment.runtime_state is EnvironmentState.RUNNING
                else 0
            ),
            db_bytes=self.gauge.get(f"{key}:db"),
            filestore_bytes=self.gauge.get(f"{key}:fs"),
            backup_local_bytes=backups.get(StorageType.LOCAL.value, 0),
            backup_remote_bytes=backups.get(StorageType.S3.value, 0) + kept_files,
            measured_at=self.gauge.measured_at(f"{key}:db"),
            failing=await self.answers.failing(environment, health),
            container_status=vitals.status if vitals is not None else "",
            health=vitals.health if vitals is not None else "",
            restart_count=vitals.restart_count if vitals is not None else 0,
            oom_killed=vitals.oom_killed if vitals is not None else False,
            memory_bytes=load.memory_bytes,
            memory_limit_bytes=vitals.memory_limit_bytes if vitals is not None else 0,
            cpu_percent=load.cpu_percent,
        )

    async def database_bytes(self, environment: Environment) -> int:
        """Asked of Postgres itself. `pg_database_size` counts what the cluster has
        allocated — indexes and bloat included — which is what occupies the disk we
        are paying for, not the logical size of the rows. A database that is gone weighs
        nothing; it is not an error to log every half minute."""
        database = environment.config.pg_db_name
        if not database:
            return 0
        query = f"SELECT coalesce(sum(pg_database_size(datname)), 0) FROM pg_database WHERE datname = '{database}'"
        result = await self.docker.run_command(
            POSTGRES_CONTAINER_NAME, ["psql", "-U", POSTGRES_SUPERUSER, "-d", "postgres", "-tAc", query]
        )
        if result.exit_code != 0:
            raise RuntimeError(f"pg_database_size failed for {database}: {result.output.strip()}")
        return int(result.output.strip() or 0)

    async def filestore_bytes(self, environment: Environment) -> int:
        """The attachments, which outweigh the database in most real deployments —
        counting only Postgres understates a live instance several times over."""
        if not environment.container_id:
            return 0
        result = await self.docker.run_command(environment.container_id, ["du", "-sb", ODOO_DATA_DIR])
        if result.exit_code != 0:
            raise RuntimeError(f"du failed in {environment.container_id}: {result.output.strip()}")
        return int(result.output.split()[0])
