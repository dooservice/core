"""A server the internet cannot reach, serving HTTPS anyway.

What is pinned here: the private key is made on this machine, stays at 0600 and is
never part of anything that leaves; the certificate arrives already signed and is
picked up from a watched directory, so no challenge is ever answered here and no
resolver is configured; and a server that is reachable keeps behaving exactly as
before.
"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import uuid

import pytest

from dooservice_models import (
    Environment,
    EnvironmentConfig,
    EnvironmentMode,
    ProxyConfig,
    ProxyTlsConfig,
    TlsMode,
)
from dooservice_sdk.bootstrap.traefik import TraefikProxyService
from dooservice_sdk.environments.odoo import OdooRoutingLabels
from dooservice_sdk.proxy.certificates import CertificateStore

from .offline_docker import OfflineDocker

pytestmark = pytest.mark.anyio

DOMAINS = ["northwind.interno.dooservice.sh", "northwind-development-ab12.interno.dooservice.sh"]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def proxy(mode: str, acme_email: str = "soporte@example.com") -> ProxyConfig:
    return ProxyConfig(
        base_domain="interno.dooservice.sh",
        tls=ProxyTlsConfig(
            enabled=mode != TlsMode.NONE,
            acme_email=acme_email,
            mode=mode,
        ),
    )


class TestSigningRequest:
    async def test_the_key_is_made_here_kept_private_and_never_in_the_request(self, tmp_path: Path) -> None:
        store = CertificateStore(tmp_path / "certs")

        csr = await store.signing_request(DOMAINS)

        assert csr.startswith("-----BEGIN CERTIFICATE REQUEST-----")
        assert "PRIVATE KEY" not in csr
        assert store.key_path.stat().st_mode & 0o777 == 0o600

    async def test_the_request_names_every_domain(self, tmp_path: Path) -> None:
        if shutil.which("openssl") is None:
            pytest.skip("openssl is not installed")
        store = CertificateStore(tmp_path / "certs")

        csr = await store.signing_request(DOMAINS)

        printed = subprocess.run(
            ["openssl", "req", "-noout", "-text"],
            input=csr,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for domain in DOMAINS:
            assert domain in printed

    async def test_renewing_reuses_the_same_key(self, tmp_path: Path) -> None:
        store = CertificateStore(tmp_path / "certs")

        await store.signing_request(DOMAINS)
        key = store.key_path.read_text()
        await store.signing_request(DOMAINS)

        assert store.key_path.read_text() == key

    async def test_a_request_without_domains_is_refused(self, tmp_path: Path) -> None:
        store = CertificateStore(tmp_path / "certs")

        with pytest.raises(Exception, match="no domain"):
            await store.signing_request([])


class TestInstalling:
    def test_traefik_is_told_where_both_halves_are(self, tmp_path: Path) -> None:
        store = CertificateStore(tmp_path / "certs")

        store.install("-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----")

        dynamic = (store.directory / "certificates.yml").read_text()
        assert "/certs/server.crt" in dynamic
        assert "/certs/server.key" in dynamic
        assert store.certificate_path.read_text().endswith("\n")

    def test_what_is_not_a_certificate_is_refused(self, tmp_path: Path) -> None:
        store = CertificateStore(tmp_path / "certs")

        with pytest.raises(Exception, match="not a certificate"):
            store.install('{"error": "rate limited"}')


class TestTraefik:
    def test_a_private_server_answers_no_challenge_and_watches_the_directory(self, tmp_path: Path) -> None:
        service = TraefikProxyService(OfflineDocker(), proxy(TlsMode.SUPPLIED), tmp_path / "le", tmp_path / "certs")

        command = service.build_command()
        spec = service.build_spec()

        assert "--providers.file.directory=/certs" in command
        assert "--providers.file.watch=true" in command
        assert not [flag for flag in command if "acme" in flag]
        assert "--entrypoints.web.http.redirections.entryPoint.to=websecure" in command
        assert spec.volumes[str(tmp_path / "certs")] == "/certs"

    def test_a_reachable_server_still_answers_http_01(self, tmp_path: Path) -> None:
        service = TraefikProxyService(OfflineDocker(), proxy(TlsMode.ACME_HTTP), tmp_path / "le", tmp_path / "certs")
        service.ensure_acme_storage()

        command = service.build_command()

        assert [flag for flag in command if "httpchallenge" in flag]
        assert "--providers.file.directory=/certs" in command
        assert "--entrypoints.websecure.http.middlewares=dooservice-status@file" in command

    def test_without_tls_nothing_is_redirected(self, tmp_path: Path) -> None:
        service = TraefikProxyService(
            OfflineDocker(), proxy(TlsMode.NONE, acme_email=""), tmp_path / "le", tmp_path / "certs"
        )

        command = service.build_command()

        assert not [flag for flag in command if "acme" in flag or "redirections" in flag]


class TestRoutingLabels:
    def labels(self, from_file: bool) -> dict[str, str]:
        environment = Environment(
            id=uuid.UUID(int=1),
            name="northwind",
            project_id=uuid.UUID(int=2),
            mode=EnvironmentMode.PRODUCTION,
            config=EnvironmentConfig(primary_domain="northwind.interno.dooservice.sh", base_workers=2),
        )
        return OdooRoutingLabels(
            environment,
            "dooservice",
            tls_enabled=True,
            certificates_from_file=from_file,
        ).build()

    def test_a_private_server_names_no_resolver(self) -> None:
        """Every router, including the one for long polling: Traefik drops a router that
        names a resolver it does not have, and drops it quietly, so an environment with
        workers answered nothing at all while its neighbours worked."""
        labels = self.labels(from_file=True)

        assert labels["traefik.http.routers.northwind.tls"] == "true"
        assert labels["traefik.http.routers.northwind-lp.tls"] == "true"
        assert not [key for key in labels if key.endswith(".tls.certresolver")]

    def test_a_reachable_server_still_names_one(self) -> None:
        labels = self.labels(from_file=False)

        assert [key for key in labels if key.endswith(".tls.certresolver")]
