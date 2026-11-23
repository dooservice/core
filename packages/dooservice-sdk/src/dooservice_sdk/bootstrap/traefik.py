"""Traefik proxy container lifecycle manager."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from docker.errors import NotFound

from dooservice_docker import DockerClient
from dooservice_models import (
    DOCKER_API_CONTAINER_NAME,
    DOCKER_API_NETWORK_NAME,
    DOCKER_API_PORT,
    TRAEFIK_HTTP_PORT,
    TRAEFIK_HTTPS_PORT,
    TRAEFIK_IMAGE,
    ContainerSpec,
    ContainerState,
    ProxyConfig,
    ProxyStatus,
    RestartPolicy,
)
from dooservice_models.constants import CONTAINER_LOG_OPTIONS, SPEC_LABEL

from ..platform.pins import ImagePins
from ..proxy.constants import ACME_HTTP_RESOLVER, ACME_RESOLVER, MOUNT as CERTIFICATES_MOUNT, PROXY_RESPONSE_TIMEOUT
from ..status.routing import StatusRouting
from .constants import FINGERPRINT_LENGTH


class TraefikProxyService:
    def __init__(
        self,
        docker: DockerClient,
        proxy_config: ProxyConfig,
        letsencrypt_dir: Path,
        certificates_dir: Path | None = None,
        pins: ImagePins | None = None,
    ) -> None:
        self.docker = docker
        self.pins = pins or ImagePins()
        self.proxy_config = proxy_config
        self.letsencrypt_dir = letsencrypt_dir
        self.certificates_dir = certificates_dir or letsencrypt_dir.parent / "certs"

    def build_spec(self) -> ContainerSpec:
        config = self.proxy_config
        return ContainerSpec(
            image=self.pins.infrastructure("traefik", TRAEFIK_IMAGE),
            name=config.container_name,
            command=self.build_command(),
            ports={TRAEFIK_HTTP_PORT: config.http_port, TRAEFIK_HTTPS_PORT: config.https_port},
            udp_ports={TRAEFIK_HTTPS_PORT: config.https_port} if self.http3 else {},
            volumes={
                str(self.letsencrypt_dir): "/letsencrypt",
                str(self.certificates_dir): CERTIFICATES_MOUNT,
            },
            labels=self.build_labels(),
            network=config.network_name,
            more_networks=[DOCKER_API_NETWORK_NAME],
            restart_policy=RestartPolicy.UNLESS_STOPPED,
            log_options=dict(CONTAINER_LOG_OPTIONS),
        )

    @property
    def http3(self) -> bool:
        """HTTP/3 rides on TLS, so only a server that serves it has it."""
        tls = self.proxy_config.tls
        return tls.from_file or tls.from_acme

    def build_command(self) -> list[str]:
        config = self.proxy_config
        command = [
            "--providers.docker=true",
            f"--providers.docker.endpoint=tcp://{DOCKER_API_CONTAINER_NAME}:{DOCKER_API_PORT}",
            "--providers.docker.exposedbydefault=false",
            f"--providers.docker.network={config.network_name}",
            f"--entrypoints.web.address=:{TRAEFIK_HTTP_PORT}",
            f"--entrypoints.websecure.address=:{TRAEFIK_HTTPS_PORT}",
            "--entrypoints.websecure.transport.respondingTimeouts.readTimeout=300s",
            # A websocket lasts as long as the session does —Odoo keeps them for an
            # hour— and this is what cut them at five minutes: the proxy cannot hold a
            # write deadline shorter than what the application expects to keep open.
            # Writing only: reading keeps its deadline, which is what holds back a client
            # that starts sending a request and never finishes it.
            "--entrypoints.websecure.transport.respondingTimeouts.writeTimeout=0",
            "--entrypoints.websecure.transport.respondingTimeouts.idleTimeout=3700s",
            "--serversTransport.forwardingTimeouts.dialTimeout=30s",
            # Above Odoo's own `limit_time_real`: a long report is ended by Odoo, which says
            # why, not by the proxy with a 504 while Odoo goes on working.
            f"--serversTransport.forwardingTimeouts.responseHeaderTimeout={PROXY_RESPONSE_TIMEOUT}",
            "--serversTransport.forwardingTimeouts.idleConnTimeout=90s",
            "--log.level=INFO",
            # One JSON line per request on the container's own log, which the agent reads to
            # count each instance's requests, errors and response times.
            "--accesslog=true",
            "--accesslog.format=json",
            *StatusRouting(config).command(CERTIFICATES_MOUNT, self.certificates_dir),
        ]
        tls = config.tls
        if tls.from_file:
            # A server on a private network: the certificate is issued elsewhere and
            # dropped in the watched directory, so there is no challenge to answer and
            # no resolver to configure.
            command += [
                "--entrypoints.web.http.redirections.entryPoint.to=websecure",
                "--entrypoints.web.http.redirections.entryPoint.scheme=https",
                "--entrypoints.web.http.redirections.entryPoint.permanent=true",
            ]
        elif tls.from_acme:
            command += [
                "--entrypoints.web.http.redirections.entryPoint.to=websecure",
                "--entrypoints.web.http.redirections.entryPoint.scheme=https",
                "--entrypoints.web.http.redirections.entryPoint.permanent=true",
                f"--certificatesresolvers.{ACME_RESOLVER}.acme.email={tls.acme_email}",
                f"--certificatesresolvers.{ACME_RESOLVER}.acme.storage=/letsencrypt/acme.json",
            ]
            # HTTP-01 for everything. The DNS-01 branch that used to sit here needed a
            # provider token on this machine and, since no wildcard certificate was
            # ever actually requested, bought nothing in exchange for holding one.
            # What made HTTP-01 unreliable was the record not existing yet when
            # Traefik first asked; the orchestrator now creates it before this
            # container is ever told about the domain.
            command.append(f"--certificatesresolvers.{ACME_RESOLVER}.acme.httpchallenge.entrypoint=web")
            command += [
                f"--certificatesresolvers.{ACME_HTTP_RESOLVER}.acme.email={tls.acme_email}",
                f"--certificatesresolvers.{ACME_HTTP_RESOLVER}.acme.storage=/letsencrypt/acme-http.json",
                f"--certificatesresolvers.{ACME_HTTP_RESOLVER}.acme.httpchallenge.entrypoint=web",
            ]
            if tls.staging:
                staging_url = "https://acme-staging-v02.api.letsencrypt.org/directory"
                command += [
                    f"--certificatesresolvers.{ACME_RESOLVER}.acme.caserver={staging_url}",
                    f"--certificatesresolvers.{ACME_HTTP_RESOLVER}.acme.caserver={staging_url}",
                ]
        if self.http3:
            command += [
                "--entrypoints.websecure.http3=true",
                f"--entrypoints.websecure.http3.advertisedport={config.https_port}",
            ]
        if config.dashboard_enabled:
            command += ["--api.dashboard=true", "--api.insecure=false"]
        return command

    def build_labels(self) -> dict[str, str]:
        config = self.proxy_config
        spec = StatusRouting(config).spec(self.certificates_dir)
        made = json.dumps([spec, self.build_command(), CONTAINER_LOG_OPTIONS])
        labels: dict[str, str] = {
            "traefik.enable": "true",
            SPEC_LABEL: hashlib.sha256(made.encode()).hexdigest()[:FINGERPRINT_LENGTH],
        }
        if config.dashboard_enabled:
            host = config.dashboard_host()
            if host:
                labels.update(
                    {
                        "traefik.http.routers.dashboard.rule": f"Host(`{host}`)",
                        "traefik.http.routers.dashboard.entrypoints": "websecure",
                        "traefik.http.routers.dashboard.tls": "true",
                        "traefik.http.routers.dashboard.tls.certresolver": ACME_RESOLVER,
                        "traefik.http.routers.dashboard.service": "api@internal",
                    }
                )
        return labels

    def ensure_acme_storage(self) -> None:
        self.certificates_dir.mkdir(parents=True, exist_ok=True)
        StatusRouting(self.proxy_config).write(self.certificates_dir)
        self.letsencrypt_dir.mkdir(parents=True, exist_ok=True)
        for filename in ("acme.json", "acme-http.json"):
            path = self.letsencrypt_dir / filename
            path.touch(exist_ok=True)
            path.chmod(0o600)

    async def ensure_running(self) -> None:
        await self.docker.ensure_network(self.proxy_config.network_name)
        self.ensure_acme_storage()
        try:
            info = await self.docker.inspect_container(self.proxy_config.container_name)
        except NotFound:
            spec = self.build_spec()
            await self.docker.ensure_image(spec.image)
            container_id = await self.docker.create_container(spec)
            await self.docker.start_container(container_id)
            return
        if info.state != ContainerState.RUNNING:
            await self.docker.start_container(self.proxy_config.container_name)

    async def stop(self) -> None:
        await self.docker.stop_container(self.proxy_config.container_name)

    async def destroy(self) -> None:
        await self.docker.remove_container(self.proxy_config.container_name, force=True)

    async def status(self) -> ProxyStatus:
        try:
            info = await self.docker.inspect_container(self.proxy_config.container_name)
        except NotFound:
            return ProxyStatus(
                running=False,
                base_domain=self.proxy_config.base_domain,
                secondary_domains=self.proxy_config.secondary_domains,
            )
        return ProxyStatus(
            running=info.state == ContainerState.RUNNING,
            base_domain=self.proxy_config.base_domain,
            secondary_domains=self.proxy_config.secondary_domains,
            container_id=info.id,
            dashboard_domain=self.proxy_config.dashboard_host(),
        )
