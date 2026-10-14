"""A shared container replaced on a new image, or left exactly as it was."""

from __future__ import annotations

import pytest

from dooservice_models import ContainerSpec
from dooservice_sdk.errors import PlatformStepFailedError
from dooservice_sdk.platform import health as health_module
from dooservice_sdk.platform.swap import ContainerSwap

from .offline_docker import OfflineDocker


class FakeDocker(OfflineDocker):
    def __init__(self, new_health: str) -> None:
        super().__init__()
        self.new_health = new_health
        self.containers: dict[str, str] = {"dooservice-pgdog": "old"}
        self.events: list[str] = []

    async def remove_container(self, container_id: str, force: bool = False, volumes: bool = True) -> None:
        self.events.append(f"remove {container_id}")
        self.containers.pop(container_id, None)

    async def stop_container(self, container_id: str, timeout: int = 10) -> None:
        self.events.append(f"stop {container_id}")

    async def rename_container(self, container_id: str, name: str) -> None:
        self.containers[name] = self.containers.pop(container_id)

    async def ensure_image(self, image: str, reference: str = "") -> None:
        self.events.append(f"ensure {image}")

    async def create_container(self, spec: ContainerSpec) -> str:
        self.containers[spec.name] = "new"
        return spec.name

    async def start_container(self, container_id: str) -> None:
        self.events.append(f"start {self.containers[container_id]}")

    async def health_of(self, container_id: str) -> str:
        return self.new_health if self.containers.get(container_id) == "new" else "healthy"


def spec() -> ContainerSpec:
    return ContainerSpec(image="ghcr.io/pgdogdev/pgdog@sha256:" + "d" * 64, name="dooservice-pgdog")


async def test_a_healthy_replacement_stays_and_the_old_one_goes() -> None:
    docker = FakeDocker("healthy")
    await ContainerSwap(docker).replace("pgdog", spec(), 5, 1)
    assert docker.containers == {"dooservice-pgdog": "new"}


async def test_an_unhealthy_replacement_brings_the_old_one_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health_module, "HEALTH_POLL_SECONDS", 0)
    docker = FakeDocker("unhealthy")
    with pytest.raises(PlatformStepFailedError):
        await ContainerSwap(docker).replace("pgdog", spec(), 5, 1)
    assert docker.containers == {"dooservice-pgdog": "old"}
    assert docker.events[-1] == "start old"
