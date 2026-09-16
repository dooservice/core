"""Lifecycle management for the shared infrastructure containers."""

from __future__ import annotations

from dooservice_db_agent import ProxyConfigRepository
from dooservice_docker import DockerClient
from dooservice_models import (
    DOOSERVICE_NETWORK_NAME,
    ProxyConfig,
    ProxyStatus,
    ProxyTlsConfig,
    TlsMode,
)

from ..config import Config
from .capture import CaptureService
from .pgdog import PgDogService
from .postgres import SharedPostgresService
from .service_status import ServiceStatus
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
    ) -> None:
        self.docker       = docker
        self.config       = config
        self.proxy_config = proxy_config
        self.network_name = network_name
        self.postgres = SharedPostgresService(docker, config.postgres, network_name)
        self.pgdog    = PgDogService(docker, config.pgdog_config_dir, config.pgdog, network_name)
        self.proxy    = TraefikProxyService(docker, proxy_config, config.letsencrypt_dir, config.certificates_dir)
        self.capture  = CaptureService(
            docker,
            network_name=network_name,
            proxy_network_name=proxy_config.network_name,
            base_domain=proxy_config.base_domain,
            api_secret=config.capture_api_secret,
            hostname=config.capture_hostname,
            tls_enabled=proxy_config.tls.enabled,
            certificates_from_file=proxy_config.tls.from_file,
        )

    async def configure(
        self,
        *,
        base_domain:       str,
        secondary_domains: list[str] | None = None,
        acme_email:        str  = "",
        staging:           bool = False,
        dashboard_enabled: bool = False,
        dashboard_domain:  str  = "",
        server_ip:         str  = "",
        tls_mode:          str  = TlsMode.ACME_HTTP,
    ) -> ProxyConfig:
        """Record what the orchestrator decided this server serves, and persist it.

        Everything here arrives from the orchestrator — at enrollment for a fresh
        server, and as a `proxy.configure` job whenever it changes afterwards. None
        of it is a secret, and there is no longer a DNS provider to build: the
        orchestrator keeps the credentials and creates the records itself.
        """
        proxy_config = await ProxyConfigRepository.get_or_default()
        proxy_config.base_domain       = base_domain.strip().lower().rstrip(".")
        proxy_config.secondary_domains = secondary_domains or []
        proxy_config.dashboard_enabled = dashboard_enabled
        proxy_config.dashboard_domain  = dashboard_domain
        proxy_config.server_ip         = server_ip or None
        proxy_config.tls = ProxyTlsConfig(
            enabled=tls_mode != TlsMode.NONE and bool(acme_email or tls_mode == TlsMode.SUPPLIED),
            acme_email=acme_email,
            staging=staging,
            mode=tls_mode,
        )
        await ProxyConfigRepository.save(proxy_config)
        self.proxy_config = proxy_config
        self.proxy = TraefikProxyService(
            self.docker, proxy_config, self.config.letsencrypt_dir, self.config.certificates_dir,
        )
        return proxy_config


    async def ensure_running(self) -> None:
        await self.docker.ensure_network(self.network_name)
        await self.postgres.ensure_running()
        await self.pgdog.ensure_running()
        await self.proxy.ensure_running()
        await self.capture.ensure_running()

    async def stop(self) -> None:
        await self.capture.stop()
        await self.proxy.stop()
        await self.pgdog.stop()
        await self.postgres.stop()

    async def destroy(self) -> None:
        await self.capture.destroy()
        await self.proxy.destroy()
        await self.pgdog.destroy()
        await self.postgres.destroy()

    async def status(self) -> tuple[ServiceStatus, ServiceStatus, ProxyStatus, ServiceStatus]:
        pg_status      = await self.postgres.status()
        pgdog_status   = await self.pgdog.status()
        proxy_status   = await self.proxy.status()
        capture_status = await self.capture.status()
        return pg_status, pgdog_status, proxy_status, capture_status
