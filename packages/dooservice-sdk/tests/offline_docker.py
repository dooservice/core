"""A Docker client for tests: the real type, with no daemon behind it.

A test's fake extends it and answers only what the code under test asks. Anything else
fails loudly, because there is no connection to fall back on.
"""

from __future__ import annotations

from dooservice_docker import DockerClient


class OfflineDocker(DockerClient):
    def __init__(self) -> None:
        self.aliases = dict
