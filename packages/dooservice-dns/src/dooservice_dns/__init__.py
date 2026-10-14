"""DNS management and CNAME verification."""

from .cloudflare import CloudflareDnsManager
from .errors import (
    DnsApiError,
    DnsError,
    DnsNetworkError,
    DnsResolutionError,
    ZoneNotFoundError,
)
from .factory import DnsManagerFactory
from .manager import DnsManager
from .noop import NoopDnsManager
from .resolver import CnameResolver

__all__ = [
    "CloudflareDnsManager",
    "CnameResolver",
    "DnsApiError",
    "DnsError",
    "DnsManager",
    "DnsManagerFactory",
    "DnsNetworkError",
    "DnsResolutionError",
    "NoopDnsManager",
    "ZoneNotFoundError",
]
