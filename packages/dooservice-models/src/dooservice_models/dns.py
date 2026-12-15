"""DNS provider and verification models."""

from __future__ import annotations

from datetime import UTC, datetime

import msgspec


class DnsProvider(msgspec.Struct, tag_field="type"):
    """Base type for supported DNS providers (used by Traefik for DNS-01 cert challenge)."""


class CloudflareToken(DnsProvider, tag="cloudflare_token"):
    api_token: str


class CloudflareGlobalKey(DnsProvider, tag="cloudflare_global_key"):
    email: str
    api_key: str


AnyDnsProvider = CloudflareToken | CloudflareGlobalKey


class DomainVerificationResult(msgspec.Struct):
    domain: str
    expected_target: str
    verified: bool
    resolved_target: str | None = None
    reason: str | None = None
    checked_at: datetime = msgspec.field(default_factory=lambda: datetime.now(UTC))
