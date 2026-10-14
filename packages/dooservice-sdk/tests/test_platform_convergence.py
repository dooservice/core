"""An urgent platform spares environments the wait for a deploy, never the window."""

from __future__ import annotations

from pathlib import Path
import uuid

from dooservice_models import Environment, EnvironmentMode
from dooservice_sdk import DooServiceSDK
from dooservice_sdk.config import Config
from dooservice_sdk.platform.convergence import PlatformConvergence
from dooservice_sdk.platform.environments import EnvironmentImages


class PendingImages(EnvironmentImages):
    """One environment waiting for its new image, and a record of what was renewed."""

    def __init__(self) -> None:
        self.renewed: list[str] = []

    async def pending(self) -> list[Environment]:
        return [Environment(id=uuid.uuid4(), name="shop", project_id=uuid.uuid4(), mode=EnvironmentMode.PRODUCTION)]

    def due(self, environment: Environment, urgent: bool) -> bool:
        return urgent

    async def renew(self, environment: Environment, backup: bool = True) -> bool:
        self.renewed.append(environment.name)
        return True


class Convergence(PlatformConvergence):
    def __init__(self, data_dir: Path, pending: PendingImages) -> None:
        super().__init__(DooServiceSDK(Config(data_dir=data_dir)))
        self.pending = pending

    def images(self) -> EnvironmentImages:
        return self.pending


async def test_an_urgent_platform_waits_for_the_window_to_restart_an_environment(tmp_path: Path) -> None:
    images = PendingImages()
    assert await Convergence(tmp_path, images).environments(False, True)
    assert images.renewed == []


async def test_inside_the_window_an_urgent_platform_does_not_wait_two_weeks(tmp_path: Path) -> None:
    images = PendingImages()
    assert not await Convergence(tmp_path, images).environments(True, True)
    assert images.renewed == ["shop"]
