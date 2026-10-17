"""DooServiceSDK — unified entry point for all services."""

from __future__ import annotations

import docker as docker_sdk
from dooservice_git.checkout import Git

from dooservice_db_agent import AgentDatabase, ProxyConfigRepository
from dooservice_docker import DockerClient

from .backup import BackupService, OrchestratorStorage
from .bootstrap import Bootstrap, PgDogConfig, PostgresProvisioning
from .config import Config
from .domains import DomainService
from .environments import EnvironmentService
from .errors import SdkNotOpenError
from .health import DatabaseHealth
from .platform.environments import EnvironmentImages
from .platform.pins import ImagePins
from .projects import ProjectService
from .proxy import ProxyService
from .status import StatusBoard
from .tunnel import TunnelService
from .usage import UsageCollector


class OpenServices:
    """What exists only between entering the SDK and leaving it: they need Docker and the database."""

    def __init__(
        self, docker: DockerClient, pgdog: PgDogConfig, pg: PostgresProvisioning, bootstrap: Bootstrap
    ) -> None:
        self.docker = docker
        self.pgdog = pgdog
        self.pg = pg
        self.bootstrap = bootstrap


class DooServiceSDK:
    def __init__(self, config: Config) -> None:
        self.agent_config = config
        self.pins = ImagePins(config.platform_dir)
        self.open_services: OpenServices | None = None
        self.usage_collector: UsageCollector | None = None
        self.status_board = StatusBoard(config.status_dir)

    @classmethod
    def from_env(cls) -> DooServiceSDK:
        return cls(Config.from_env())

    async def __aenter__(self) -> DooServiceSDK:
        await self.open()
        return self

    async def __aexit__(self, *_) -> None:
        await self.close()

    @property
    def services(self) -> OpenServices:
        if self.open_services is None:
            raise SdkNotOpenError()
        return self.open_services

    @property
    def config(self) -> Config:
        return self.agent_config

    @property
    def bootstrap(self) -> Bootstrap:
        return self.services.bootstrap

    @property
    def tunnel(self) -> TunnelService:
        """The way out to a relay, for a server nobody can reach from outside.

        Built per call like the other stateless services: it owns a file and a
        network interface, and holding one would only mean holding a path.
        """
        return TunnelService(self.agent_config.data_dir)

    @property
    def projects(self) -> ProjectService:
        return ProjectService(self.agent_config.projects_dir)

    @property
    def environments(self) -> EnvironmentService:
        return EnvironmentService(
            self.docker,
            self.pgdog,
            self.services.pg,
            self.agent_config.projects_dir,
            self.pins,
            self.agent_config.certificates_dir,
        )

    @property
    def backups(self) -> BackupService:
        """Backups, and the orchestrator that says where they go.

        There are no credentials to build a client with any more: this asks for signed
        URLs and uploads with those. A server with no orchestrator to ask keeps its
        backups on its own disk.
        """
        storage = OrchestratorStorage(self.agent_config.orchestrator_url, self.agent_config.nats_creds_path)
        return BackupService(self.docker, self.agent_config.projects_dir, storage, self.pins)

    @property
    def environment_images(self) -> EnvironmentImages:
        """Environments taking the Odoo image the platform pins: at a deploy, in the window, or when asked."""
        return EnvironmentImages(self.docker, self.environments, self.backups, self.pins)

    @property
    def health(self) -> DatabaseHealth:
        """Read-only inspection of an environment's database. Holds nothing, so it is
        built per call rather than cached like the collector, which keeps gauges."""
        return DatabaseHealth(self.docker)

    @property
    def usage(self) -> UsageCollector:
        """Held rather than rebuilt, unlike the services above: it carries the cached
        measurements, and a fresh one every heartbeat would re-walk every filestore
        once a minute."""
        if self.usage_collector is None:
            self.usage_collector = UsageCollector(self.docker)
        return self.usage_collector

    @property
    def status(self) -> StatusBoard:
        """Each address's card for the status page. Held, like the collector: the jobs
        under way hold their addresses in it, and the round must not write over them."""
        return self.status_board

    @property
    def proxy(self) -> ProxyService:
        return ProxyService()

    @property
    def domains(self) -> DomainService:
        return DomainService()

    @property
    def git(self) -> Git:
        """Everything this server does with git, for this agent's projects directory."""
        config = self.agent_config
        return Git(config.projects_dir, gitd_socket=config.gitd_socket)

    @property
    def docker(self) -> DockerClient:
        return self.services.docker

    @property
    def pgdog(self) -> PgDogConfig:
        return self.services.pgdog

    async def open(self) -> None:
        self.agent_config.db_path.parent.mkdir(parents=True, exist_ok=True)
        await AgentDatabase.init_db(f"sqlite://{self.agent_config.db_path}")
        docker = DockerClient(docker_sdk.from_env())
        docker.aliases = self.pins.document.aliases
        pgdog = PgDogConfig(
            docker,
            self.agent_config.pgdog_config_dir,
            default_pool_size=self.agent_config.pgdog.default_pool_size,
            maintenance_pool_size=self.agent_config.pgdog.maintenance_pool_size,
        )
        proxy_config = await ProxyConfigRepository.get_or_default()
        bootstrap = Bootstrap(docker, self.agent_config, proxy_config, pins=self.pins)
        self.open_services = OpenServices(docker, pgdog, PostgresProvisioning(docker), bootstrap)

    async def close(self) -> None:
        if self.open_services is not None:
            self.open_services.docker.close()
        await AgentDatabase.close_db()
