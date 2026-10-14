"""A new environment is refused before an Odoo image it needs fills the disk."""

from __future__ import annotations

from collections import namedtuple
from pathlib import Path

import pytest

from dooservice_sdk.bootstrap import PgDogConfig, PostgresProvisioning
from dooservice_sdk.environments import service as service_module
from dooservice_sdk.environments.service import EnvironmentService
from dooservice_sdk.errors import NotEnoughDiskError

from .offline_docker import OfflineDocker

Usage = namedtuple("Usage", "total used free")


class Images(OfflineDocker):
    def __init__(self, here: set[str]) -> None:
        super().__init__()
        self.here = here

    async def image_id(self, image: str) -> str:
        return "id" if image in self.here else ""


def service(tmp_path: Path, here: set[str]) -> EnvironmentService:
    docker = Images(here)
    return EnvironmentService(docker, PgDogConfig(docker, tmp_path / "pgdog"), PostgresProvisioning(docker), tmp_path)


async def test_an_image_not_here_needs_room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service_module.shutil, "disk_usage", lambda _: Usage(100, 98, 2 * 1024**3))
    with pytest.raises(NotEnoughDiskError):
        await service(tmp_path, set()).make_room_for("odoo:18.0-20261010")


async def test_an_image_already_here_needs_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service_module.shutil, "disk_usage", lambda _: Usage(100, 98, 2 * 1024**3))
    await service(tmp_path, {"odoo:18.0-20261010"}).make_room_for("odoo:18.0-20261010")
