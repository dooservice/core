"""DooServiceSDK — unified entry point for all services."""

from __future__ import annotations

import docker as docker_sdk

from dooservice_db_agent import ProxyConfigRepository, close_db, init_db
from dooservice_docker import DockerClient

from .backup import BackupService, OrchestratorStorage
from .bootstrap import Bootstrap, PgDogConfig, PostgresProvisioning
from .config import Config
from .domains import DomainService
from .environments import EnvironmentService
from .git import GitService
from .health import DatabaseHealth
from .projects import ProjectService
from .proxy import ProxyService
from .sessions import SessionService
from .tunnel import TunnelService
from .usage import UsageCollector


class DooServiceSDK:
    def __init__(self, config: Config) -> None:
        self._config = config
        self._docker: DockerClient | None = None
        self._usage: UsageCollector | None = None
        self._pgdog: PgDogConfig | None = None
        self._pg: PostgresProvisioning | None = None
        self._bootstrap: Bootstrap | None = None

    @classmethod
    def from_env(cls) -> DooServiceSDK:
        return cls(Config.from_env())

    async def __aenter__(self) -> DooServiceSDK:
        await self._open()
        return self

    async def __aexit__(self, *_) -> None:
        await self._close()

    @property
    def config(self) -> Config:
        return self._config

    @property
    def bootstrap(self) -> Bootstrap:
        return self._bootstrap

    @property
    def tunnel(self) -> TunnelService:
        """The way out to a relay, for a server nobody can reach from outside.

        Built per call like the other stateless services: it owns a file and a
        network interface, and holding one would only mean holding a path.
        """
        return TunnelService(self._config.data_dir)

    @property
    def projects(self) -> ProjectService:
        return ProjectService(self._config.projects_dir)

    @property
    def environments(self) -> EnvironmentService:
        return EnvironmentService(self._docker, self._pgdog, self._pg, self._config.projects_dir)

    @property
    def backups(self) -> BackupService:
        """Backups, and the orchestrator that says where they go.

        There are no credentials to build a client with any more: this asks for signed
        URLs and uploads with those. A server with no orchestrator to ask keeps its
        backups on its own disk.
        """
        storage = OrchestratorStorage(self._config.orchestrator_url, self._config.nats_creds_path)
        return BackupService(self._docker, self._config.projects_dir, storage)

    @property
    def sessions(self) -> SessionService:
        """Configuration sessions: read an environment, plan and propose.

        Built per call like the other stateless services, and holding no credential: the
        provider, the key and the model arrive with each job, because they belong to the
        organization that asked and not to the server that answers.
        """
        return SessionService(self._docker, self._config.projects_dir)

    @property
    def health(self) -> DatabaseHealth:
        """Read-only inspection of an environment's database. Holds nothing, so it is
        built per call rather than cached like the collector, which keeps gauges."""
        return DatabaseHealth(self._docker)

    @property
    def usage(self) -> UsageCollector:
        """Held rather than rebuilt, unlike the services above: it carries the cached
        measurements, and a fresh one every heartbeat would re-walk every filestore
        once a minute."""
        if self._usage is None:
            self._usage = UsageCollector(self._docker)
        return self._usage

    @property
    def proxy(self) -> ProxyService:
        return ProxyService()

    @property
    def domains(self) -> DomainService:
        return DomainService()

    @property
    def git(self) -> GitService:
        return GitService(self._config.projects_dir)

    @property
    def docker(self) -> DockerClient:
        return self._docker

    @property
    def pgdog(self) -> PgDogConfig:
        return self._pgdog

    async def _open(self) -> None:
        self._config.db_path.parent.mkdir(parents=True, exist_ok=True)
        await init_db(f"sqlite://{self._config.db_path}")
        self._docker = DockerClient(docker_sdk.from_env())
        self._pgdog = PgDogConfig(
            self._docker,
            self._config.pgdog_config_dir,
            default_pool_size=self._config.pgdog.default_pool_size,
            maintenance_pool_size=self._config.pgdog.maintenance_pool_size,
        )
        self._pg = PostgresProvisioning(self._docker)

        proxy_config = await ProxyConfigRepository.get_or_default()
        self._bootstrap = Bootstrap(self._docker, self._config, proxy_config)

    async def _close(self) -> None:
        if self._docker:
            self._docker.close()
        await close_db()
