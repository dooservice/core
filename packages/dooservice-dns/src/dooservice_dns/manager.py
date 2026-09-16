"""DnsManager protocol — contract every DNS manager implementation must satisfy."""

from __future__ import annotations

from typing import Protocol


class DnsManager(Protocol):
    async def ensure_record(self, fqdn: str, target: str) -> None:
        """Create or update a DNS record fqdn → target. Idempotent.

        Record type inferred from target:
          IP address  → A record
          Hostname    → CNAME record
        """
        ...

    async def remove_record(self, fqdn: str) -> None: ...

    async def add_text_record(self, fqdn: str, value: str) -> None:
        """Add a TXT record, keeping any other value already there.

        This is what a DNS-01 challenge is answered with, and an order for two names
        puts two values under the same `_acme-challenge` name, so adding must not
        replace.
        """
        ...

    async def remove_text_record(self, fqdn: str, value: str) -> None:
        """Remove one TXT value, leaving the rest of the name alone."""
        ...

    async def close(self) -> None: ...
