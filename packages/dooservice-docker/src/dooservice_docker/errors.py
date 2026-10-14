"""Errors raised when talking to the Docker daemon."""

from __future__ import annotations


class DockerError(Exception):
    """Base class for failures of the Docker daemon adapter."""


class CommandGaveNoResultError(DockerError):
    def __init__(self, container_id: str, command: list[str]) -> None:
        super().__init__(f"{command[0]} in {container_id} ended without an exit code or output")


class ExecStartFailedError(DockerError):
    def __init__(self, exec_id: str, status: str) -> None:
        super().__init__(f"could not attach to exec {exec_id}: {status}")


class DockerSocketUnavailableError(DockerError):
    """Interactive sessions need the daemon's local socket to hijack a connection."""

    def __init__(self, host: str) -> None:
        super().__init__(f"interactive exec needs a local unix socket, and Docker is at {host}")


class ImagePullFailedError(DockerError):
    """What the registry or the network actually said.

    Docker reports a failed pull inside the progress stream and then answers that the
    image is not there, so the error that reaches somebody installing a server reads
    «No such image» when the truth was a name that does not resolve, a daemon with no
    route out or a registry that refused. This carries the real sentence.
    """

    def __init__(self, image: str, reason: str) -> None:
        super().__init__(f"could not pull {image}: {reason}")
