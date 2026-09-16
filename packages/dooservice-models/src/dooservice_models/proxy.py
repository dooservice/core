"""Proxy and TLS configuration models."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

import msgspec

from .constants import (
    DOOSERVICE_NETWORK_NAME,
    TRAEFIK_CONTAINER_NAME,
    TRAEFIK_HTTP_PORT,
    TRAEFIK_HTTPS_PORT,
)


class TlsMode(StrEnum):
    """Where this server's certificates come from.

    `acme_http` is a server the internet can reach: Traefik answers the HTTP-01
    challenge itself. `supplied` is a server on a private network: it makes a key and
    a signing request, the orchestrator has the certificate issued by validating over
    DNS, and Traefik serves what comes back from a file. `none` is HTTP only.
    """

    ACME_HTTP = "acme_http"
    SUPPLIED  = "supplied"
    NONE      = "none"


class ProxyTlsConfig(msgspec.Struct):
    """How this proxy gets its certificates. Note what is absent: DNS credentials.

    They used to live here, which meant a provider API token sat in the agent's own
    database, on a machine its customer has root on. The orchestrator holds them now
    and creates every record itself, so the proxy only ever answers an HTTP-01
    challenge — which needs the record to already exist and nothing else.

    `use_wildcard` went with them. It only ever chose the challenge type: no
    `acme.domains.main` was emitted anywhere, so every host got its own certificate
    either way and the flag never bought the wildcard it named.
    """

    enabled:    bool = msgspec.field(default=False)
    acme_email: str  = msgspec.field(default="")
    staging:    bool = msgspec.field(default=False)
    mode:       str  = msgspec.field(default=TlsMode.ACME_HTTP)

    @property
    def from_acme(self) -> bool:
        return self.enabled and self.mode == TlsMode.ACME_HTTP

    @property
    def from_file(self) -> bool:
        return self.enabled and self.mode == TlsMode.SUPPLIED


class ProxyConfig(msgspec.Struct):
    network_name:      str            = msgspec.field(default=DOOSERVICE_NETWORK_NAME)
    container_name:    str            = msgspec.field(default=TRAEFIK_CONTAINER_NAME)
    base_domain:       str            = msgspec.field(default="")
    secondary_domains: list[str]      = msgspec.field(default_factory=list)
    http_port:         int            = msgspec.field(default=TRAEFIK_HTTP_PORT)
    https_port:        int            = msgspec.field(default=TRAEFIK_HTTPS_PORT)
    dashboard_enabled: bool           = msgspec.field(default=False)
    dashboard_domain:  str            = msgspec.field(default="")
    container_id:      str | None     = msgspec.field(default=None)
    server_ip:         str | None     = msgspec.field(default=None)
    tls:               ProxyTlsConfig = msgspec.field(default_factory=ProxyTlsConfig)
    created_at:        datetime       = msgspec.field(default_factory=lambda: datetime.now(UTC))
    updated_at:        datetime       = msgspec.field(default_factory=lambda: datetime.now(UTC))

    def primary_domain_for(self, environment_name: str, base_domain: str = "") -> str:
        root = base_domain or self.base_domain
        return f"{environment_name}.{root}" if root else ""

    def all_base_domains(self) -> list[str]:
        domains = [self.base_domain] if self.base_domain else []
        return domains + self.secondary_domains

    def dashboard_host(self) -> str:
        if self.dashboard_domain:
            return self.dashboard_domain
        return f"traefik.{self.base_domain}" if self.base_domain else ""


class ProxyStatus(msgspec.Struct):
    running:           bool       = msgspec.field(default=False)
    base_domain:       str        = msgspec.field(default="")
    secondary_domains: list[str]  = msgspec.field(default_factory=list)
    container_id:      str | None = msgspec.field(default=None)
    dashboard_domain:  str        = msgspec.field(default="")
