"""Errors raised when talking to the Docker daemon."""

from __future__ import annotations


class DockerError(Exception):
    """Base class for failures of the Docker daemon adapter."""


class ExecStartFailedError(DockerError):
    def __init__(self, exec_id: str, status: str) -> None:
        super().__init__(f"could not attach to exec {exec_id}: {status}")


class DockerSocketUnavailableError(DockerError):
    """Interactive sessions need the daemon's local socket to hijack a connection."""

    def __init__(self, host: str) -> None:
        super().__init__(f"interactive exec needs a local unix socket, and Docker is at {host}")
