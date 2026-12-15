"""Instantiate the right DnsManager from an AnyDnsProvider config."""

from __future__ import annotations

from dooservice_models import AnyDnsProvider

from .cloudflare import CloudflareDnsManager
from .manager import DnsManager
from .noop import NoopDnsManager


class DnsManagerFactory:
    """The DNS manager a provider's credentials call for."""

    @staticmethod
    def create_dns_manager(provider: AnyDnsProvider | None) -> DnsManager:
        if provider is None:
            return NoopDnsManager()
        return CloudflareDnsManager(provider)
