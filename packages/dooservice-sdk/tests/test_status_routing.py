"""What an environment's page says, and how the proxy reaches the page."""

from __future__ import annotations

from pathlib import Path
import uuid

from dooservice_models import (
    CustomDomain,
    DomainState,
    Environment,
    EnvironmentConfig,
    EnvironmentMode,
    EnvironmentState,
    LifecycleState,
    ProxyConfig,
    ProxyTlsConfig,
)
from dooservice_sdk.status import EnvironmentAddresses, EnvironmentCase, StatusCase, StatusRouting


def environment(runtime: EnvironmentState, custom: CustomDomain | None = None) -> Environment:
    return Environment(
        id=uuid.uuid4(),
        name="erp",
        project_id=uuid.uuid4(),
        mode=EnvironmentMode.PRODUCTION,
        runtime_state=runtime,
        config=EnvironmentConfig(primary_domain="erp.acme.dooservice.sh", custom_domain=custom),
    )


class TestEnvironmentCase:
    def test_what_each_state_says(self) -> None:
        assert EnvironmentCase.of(environment(EnvironmentState.STOPPED), "") == StatusCase.STOPPED
        assert EnvironmentCase.of(environment(EnvironmentState.PROVISIONING), "") == StatusCase.CREATING
        assert EnvironmentCase.of(environment(EnvironmentState.RUNNING), "starting") == StatusCase.STARTING
        assert EnvironmentCase.of(environment(EnvironmentState.RUNNING), "unhealthy") == StatusCase.NOT_RESPONDING
        assert EnvironmentCase.of(environment(EnvironmentState.FAILED), "") == StatusCase.NOT_RESPONDING

    def test_a_deleted_environment_has_no_page(self) -> None:
        gone = environment(EnvironmentState.STOPPED)
        gone.lifecycle_state = LifecycleState.DELETED
        assert EnvironmentCase.of(gone, "") is None


class TestAddresses:
    def test_a_custom_domain_waits_for_its_certificate_until_verified(self) -> None:
        pending = environment(EnvironmentState.RUNNING, CustomDomain("ERP.acme.pe"))
        assert EnvironmentAddresses.of(pending) == ["erp.acme.dooservice.sh", "erp.acme.pe"]
        assert EnvironmentAddresses.verifying(pending) == "erp.acme.pe"
        verified = environment(EnvironmentState.RUNNING, CustomDomain("erp.acme.pe", DomainState.VERIFIED))
        assert EnvironmentAddresses.verifying(verified) == ""


class TestRouting:
    def test_with_tls_every_address_is_caught_on_websecure(self, tmp_path: Path) -> None:
        routing = StatusRouting(ProxyConfig(tls=ProxyTlsConfig(enabled=True, acme_email="ops@acme.pe")))
        routing.write(tmp_path)
        document = (tmp_path / "status.yml").read_text()
        assert 'entryPoints: ["websecure"]' in document
        assert "tls: {}" in document
        assert 'status: ["502-504"]' in document
        assert 'url: "http://dooservice-status:8080"' in document
        assert "--entrypoints.websecure.http.middlewares=dooservice-status@file" in routing.command("/certs", tmp_path)

    def test_without_tls_on_web(self, tmp_path: Path) -> None:
        routing = StatusRouting(ProxyConfig())
        routing.write(tmp_path)
        assert 'entryPoints: ["web"]' in routing.document()
        assert "tls" not in routing.document()
        assert "--entrypoints.web.http.middlewares=dooservice-status@file" in routing.command("/certs", tmp_path)

    def test_a_file_that_cannot_be_written_leaves_the_entrypoint_alone(self, tmp_path: Path) -> None:
        """A middleware that does not exist turns every router of its entrypoint off: 404 everywhere."""
        locked = tmp_path / "certs"
        locked.mkdir()
        locked.chmod(0o555)
        routing = StatusRouting(ProxyConfig(tls=ProxyTlsConfig(enabled=True, acme_email="ops@acme.pe")))

        written = routing.write(locked)

        assert not written
        assert not [flag for flag in routing.command("/certs", locked) if "middlewares" in flag]
        assert routing.spec(locked) == "no-status-pages"
        locked.chmod(0o755)
        routing.write(locked)
        assert routing.spec(locked) == "status-pages"
