"""How the proxy reaches the status page, as a file it watches.

A file and not a container's labels, because environments and the entrypoint refer to
it: a router naming a middleware that does not exist stops serving, and labels vanish
with their container. The file stays, so a status page that is down only means the
proxy's own error, as before there was one.

Three ways in: a router of the lowest priority for every address no environment is
routed at — stopped, being made, deleted, never there —, on the entrypoint, the errors
middleware for an environment that is routed and answers 502 to 504, and a second one
for 500 that only production routers name.
"""

from __future__ import annotations

import logging
from pathlib import Path

from dooservice_models import ProxyConfig
from dooservice_models.constants import STATUS_CONTAINER_NAME, STATUS_PORT

from .constants import (
    ERROR_QUERY,
    ERROR_STATUSES,
    FAILURE_MIDDLEWARE,
    FAILURE_STATUSES,
    MIDDLEWARE,
    ROUTING_FILE,
    TRAEFIK_SPEC,
    TRAEFIK_SPEC_PLAIN,
)

log = logging.getLogger(__name__)


class StatusRouting:
    def __init__(self, proxy_config: ProxyConfig) -> None:
        self.proxy_config = proxy_config

    @property
    def entrypoint(self) -> str:
        return "websecure" if self.proxy_config.tls.enabled else "web"

    def document(self) -> str:
        tls = "      tls: {}\n" if self.proxy_config.tls.enabled else ""
        return (
            "http:\n"
            "  services:\n"
            f"    {MIDDLEWARE}:\n"
            "      loadBalancer:\n"
            "        servers:\n"
            f'          - url: "http://{STATUS_CONTAINER_NAME}:{STATUS_PORT}"\n'
            "  middlewares:\n"
            f"    {MIDDLEWARE}:\n"
            "      errors:\n"
            f'        status: ["{ERROR_STATUSES}"]\n'
            f"        service: {MIDDLEWARE}\n"
            f'        query: "{ERROR_QUERY}"\n'
            f"    {FAILURE_MIDDLEWARE}:\n"
            "      errors:\n"
            f'        status: ["{FAILURE_STATUSES}"]\n'
            f"        service: {MIDDLEWARE}\n"
            f'        query: "{ERROR_QUERY}"\n'
            "  routers:\n"
            f"    {MIDDLEWARE}:\n"
            '      rule: "PathPrefix(`/`)"\n'
            "      priority: 1\n"
            f'      entryPoints: ["{self.entrypoint}"]\n'
            f"      service: {MIDDLEWARE}\n"
            f"{tls}"
        )

    def write(self, directory: Path) -> bool:
        """Whether the file is there: a directory this agent may not write in leaves the proxy without it."""
        path = directory / ROUTING_FILE
        try:
            directory.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.read_text() == self.document():
                return True
            staged = path.with_suffix(".tmp")
            staged.write_text(self.document())
            staged.replace(path)
        except OSError:
            log.warning("the proxy's status file could not be written in %s", directory, exc_info=True)
            return False
        return True

    @staticmethod
    def written(directory: Path) -> bool:
        return (directory / ROUTING_FILE).is_file()

    def spec(self, directory: Path) -> str:
        """The proxy's settings, by whether the file is there: when that changes, the proxy is replaced."""
        return TRAEFIK_SPEC if self.written(directory) else TRAEFIK_SPEC_PLAIN

    def command(self, mount: str, directory: Path) -> list[str]:
        """What the proxy needs to read the file, and the middleware only when the file defines it."""
        command = [f"--providers.file.directory={mount}", "--providers.file.watch=true"]
        if self.written(directory):
            command.append(f"--entrypoints.{self.entrypoint}.http.middlewares={MIDDLEWARE}@file")
        return command
