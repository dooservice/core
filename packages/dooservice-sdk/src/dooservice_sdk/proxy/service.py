"""Proxy use cases — record the domain this server serves and how it gets certs."""

from __future__ import annotations

from dooservice_db_agent import ProxyConfigRepository
from dooservice_models import ProxyConfig, ProxyTlsConfig, TlsMode


class ProxyService:
    """Persists what the orchestrator decided.

    Building a DNS provider out of a kind string and a bag of credentials used to
    live here. It moved to the orchestrator along with the credentials themselves:
    this side has nothing left to authenticate with, and nothing it needs to.
    """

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
        return proxy_config

    async def get(self) -> ProxyConfig:
        return await ProxyConfigRepository.get_or_default()
