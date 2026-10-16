"""Certificates the proxy keeps renewing for names no environment has any more.

Traefik keeps every certificate it was ever issued and tries to renew each one; a name
whose environment was deleted fails every time. It reads its store only when it starts and
writes it back as it runs, so the store is rewritten with the proxy stopped, a second or
two, and only when there is something to take away.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from dooservice_docker import DockerClient
from dooservice_protocol import LeftoverKind, Removed

from .owners import Owners

log = logging.getLogger(__name__)

STORES = ("acme.json", "acme-http.json")


class CertificateLeftovers:
    def __init__(self, docker: DockerClient, letsencrypt_dir: Path, proxy_container: str) -> None:
        self.docker = docker
        self.letsencrypt_dir = letsencrypt_dir
        self.proxy_container = proxy_container

    async def collect(self, owners: Owners) -> list[Removed]:
        """Looked at while the proxy runs; read again and rewritten once it has stopped, since
        it may have renewed one in between."""
        if not any(self.prune(store, owners) for store in self.stores().values()):
            return []
        removed: list[Removed] = []
        await self.docker.stop_container(self.proxy_container)
        try:
            for path, store in self.stores().items():
                gone = self.prune(store, owners)
                if gone:
                    staged = path.with_suffix(".tmp")
                    staged.write_text(json.dumps(store, indent=2))
                    staged.chmod(0o600)
                    staged.replace(path)
                    removed += [Removed(kind=LeftoverKind.CERTIFICATE, name=name) for name in gone]
        finally:
            await self.docker.start_container(self.proxy_container)
        return removed

    def stores(self) -> dict[Path, dict]:
        """The stores this agent may rewrite: one it cannot is left as it is, proxy running."""
        found: dict[Path, dict] = {}
        for path in (self.letsencrypt_dir / name for name in STORES):
            if not os.access(path, os.W_OK) or not os.access(path.parent, os.W_OK):
                continue
            try:
                found[path] = json.loads(path.read_text() or "{}")
            except (OSError, ValueError):
                log.warning("the certificate store %s cannot be read", path, exc_info=True)
        return found

    @staticmethod
    def prune(store: dict, owners: Owners) -> list[str]:
        gone: list[str] = []
        for resolver in store.values():
            if not isinstance(resolver, dict) or not isinstance(resolver.get("Certificates"), list):
                continue
            kept = []
            for certificate in resolver["Certificates"]:
                domain = certificate.get("domain") or {}
                names = [str(domain.get("main", "")).lower(), *(str(san).lower() for san in domain.get("sans") or [])]
                if any(owners.owns_hostname(name) for name in names if name):
                    kept.append(certificate)
                else:
                    gone.append(names[0])
            resolver["Certificates"] = kept
        return gone
