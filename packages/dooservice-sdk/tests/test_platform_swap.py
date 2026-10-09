"""A shared container replaced on a new image, or left exactly as it was."""

from __future__ import annotations

from typing import cast

import pytest

from dooservice_docker import DockerClient
from dooservice_models import ContainerSpec
from dooservice_sdk.errors import PlatformStepFailedError
from dooservice_sdk.platform import health as health_module
from dooservice_sdk.platform.swap import ContainerSwap


class FakeDocker:
    def __init__(self, new_health: str) -> None:
        self.new_health = new_health
        self.containers: dict[str, str] = {"dooservice-pgdog": "old"}
        self.events: list[str] = []

    async def remove_container(self, name: str, force: bool = False, volumes: bool = True) -> None:
        self.events.append(f"remove {name}")
        self.containers.pop(name, None)

    async def stop_container(self, name: str, timeout: int = 10) -> None:
        self.events.append(f"stop {name}")

    async def rename_container(self, name: str, new_name: str) -> None:
        self.containers[new_name] = self.containers.pop(name)

    async def ensure_image(self, image: str) -> None:
        self.events.append(f"ensure {image}")

    async def create_container(self, spec: ContainerSpec) -> str:
        self.containers[spec.name] = "new"
        return spec.name

    async def start_container(self, name: str) -> None:
        self.events.append(f"start {self.containers[name]}")

    async def health_of(self, name: str) -> str:
        return self.new_health if self.containers.get(name) == "new" else "healthy"


def spec() -> ContainerSpec:
    return ContainerSpec(image="ghcr.io/pgdogdev/pgdog@sha256:" + "d" * 64, name="dooservice-pgdog")


async def test_a_healthy_replacement_stays_and_the_old_one_goes() -> None:
    docker = FakeDocker("healthy")
    await ContainerSwap(cast("DockerClient", docker)).replace("pgdog", spec(), 5, 1)
    assert docker.containers == {"dooservice-pgdog": "new"}


async def test_an_unhealthy_replacement_brings_the_old_one_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health_module, "HEALTH_POLL_SECONDS", 0)
    docker = FakeDocker("unhealthy")
    with pytest.raises(PlatformStepFailedError):
        await ContainerSwap(cast("DockerClient", docker)).replace("pgdog", spec(), 5, 1)
    assert docker.containers == {"dooservice-pgdog": "old"}
    assert docker.events[-1] == "start old"
