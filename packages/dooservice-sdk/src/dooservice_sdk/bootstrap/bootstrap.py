"""Lifecycle management for the shared infrastructure containers."""

from __future__ import annotations

from dataclasses import replace

from dooservice_db_agent import ProxyConfigRepository
from dooservice_docker import DockerClient
from dooservice_models import (
    CAPTURE_CONTAINER_NAME,
    DOOSERVICE_NETWORK_NAME,
    ProxyConfig,
    ProxyStatus,
    ProxyTlsConfig,
    TlsMode,
)

from ..config import Config
from ..platform.pins import ImagePins
from .docker_api import DockerApiService
from .pgdog import PgDogService
from .postgres import SharedPostgresService
from .service_status import ServiceStatus
from .status import StatusPageService
from .traefik import TraefikProxyService


class Bootstrap:
    """Brings the full shared-infra stack up, down, or destroys it.

    Also owns the configure() use case: recording the domain and TLS settings the
    orchestrator handed down. That used to include building a DNS provider from a
    kind string and a bag of credentials; both went up to the orchestrator, which
    is now the only party that holds a provider token or talks to a DNS API.
    """

    def __init__(
        self,
        docker: DockerClient,
        config: Config,
        proxy_config: ProxyConfig,
        network_name: str = DOOSERVICE_NETWORK_NAME,
        pins: ImagePins | None = None,
    ) -> None:
        self.docker = docker
        self.pins = pins or ImagePins()
        self.config = config
        self.proxy_config = proxy_config
        self.network_name = network_name
        postgres = replace(config.postgres, superuser_password=config.superuser_password())
        self.postgres = SharedPostgresService(docker, postgres, network_name, self.pins)
        self.pgdog = PgDogService(docker, config.pgdog_config_dir, config.pgdog, network_name, self.pins)
        self.docker_api = DockerApiService(docker, self.pins)
        self.status_page = StatusPageService(docker, config.status_dir, network_name, self.pins)
        self.proxy = TraefikProxyService(
            docker,
            proxy_config,
            config.letsencrypt_dir,
            config.certificates_dir,
            self.pins,
        )

    async def configure(
        self,
        *,
        base_domain: str,
        secondary_domains: list[str] | None = None,
        acme_email: str = "",
        staging: bool = False,
        dashboard_enabled: bool = False,
        dashboard_domain: str = "",
        server_ip: str = "",
        tls_mode: str = TlsMode.ACME_HTTP,
    ) -> ProxyConfig:
        """Record what the orchestrator decided this server serves, and persist it.

        Everything here arrives from the orchestrator — at enrollment for a fresh
        server, and as a `proxy.configure` job whenever it changes afterwards. None
        of it is a secret, and there is no longer a DNS provider to build: the
        orchestrator keeps the credentials and creates the records itself.
        """
        proxy_config = await ProxyConfigRepository.get_or_default()
        proxy_config.base_domain = base_domain.strip().lower().rstrip(".")
        proxy_config.secondary_domains = secondary_domains or []
        proxy_config.dashboard_enabled = dashboard_enabled
        proxy_config.dashboard_domain = dashboard_domain
        proxy_config.server_ip = server_ip or None
        proxy_config.tls = ProxyTlsConfig(
            enabled=tls_mode != TlsMode.NONE and bool(acme_email or tls_mode == TlsMode.SUPPLIED),
            acme_email=acme_email,
            staging=staging,
            mode=tls_mode,
        )
        await ProxyConfigRepository.save(proxy_config)
        self.proxy_config = proxy_config
        self.proxy = TraefikProxyService(
            self.docker,
            proxy_config,
            self.config.letsencrypt_dir,
            self.config.certificates_dir,
            self.pins,
        )
        return proxy_config

    async def ensure_running(self) -> None:
        await self.ensure_databases()
        await self.status_page.ensure_running()
        await self.docker_api.ensure_running()
        await self.proxy.ensure_running()
        await self.forget_capture()

    async def ensure_databases(self) -> None:
        """PostgreSQL and the pooler in front of it up, for work that runs commands inside them."""
        await self.docker.ensure_network(self.network_name)
        await self.postgres.ensure_running()
        await self.pgdog.ensure_running()

    async def forget_capture(self) -> None:
        """Takes the screenshot service off a machine that still carries it.

        It ran on every server, answered on the server's own subdomain and held a
        certificate for it, and nothing in the platform ever asked it for a
        screenshot. Removing it here rather than leaving it to whoever remembers: a
        server updates its agent and the container goes, along with the reason that
        subdomain existed.
        """
        try:
            await self.docker.stop_container(CAPTURE_CONTAINER_NAME)
            await self.docker.remove_container(CAPTURE_CONTAINER_NAME, force=True)
        except Exception:
            return

    async def stop(self) -> None:
        await self.proxy.stop()
        await self.docker_api.stop()
        await self.status_page.stop()
        await self.pgdog.stop()
        await self.postgres.stop()

    async def destroy(self) -> None:
        await self.forget_capture()
        await self.proxy.destroy()
        await self.status_page.destroy()
        await self.pgdog.destroy()
        await self.postgres.destroy()

    async def status(self) -> tuple[ServiceStatus, ServiceStatus, ProxyStatus]:
        pg_status = await self.postgres.status()
        pgdog_status = await self.pgdog.status()
        proxy_status = await self.proxy.status()
        return pg_status, pgdog_status, proxy_status
