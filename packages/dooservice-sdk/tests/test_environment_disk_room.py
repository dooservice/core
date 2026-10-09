"""A new environment is refused before an Odoo image it needs fills the disk."""

from __future__ import annotations

from collections import namedtuple
from pathlib import Path
from typing import cast

import pytest

from dooservice_docker import DockerClient
from dooservice_sdk.environments import service as service_module
from dooservice_sdk.environments.service import EnvironmentService
from dooservice_sdk.errors import NotEnoughDiskError

Usage = namedtuple("Usage", "total used free")


class Images:
    def __init__(self, here: set[str]) -> None:
        self.here = here

    async def image_id(self, image: str) -> str:
        return "id" if image in self.here else ""


def service(tmp_path: Path, here: set[str]) -> EnvironmentService:
    return EnvironmentService(cast("DockerClient", Images(here)), None, None, tmp_path)  # type: ignore[arg-type]


async def test_an_image_not_here_needs_room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service_module.shutil, "disk_usage", lambda _: Usage(100, 98, 2 * 1024**3))
    with pytest.raises(NotEnoughDiskError):
        await service(tmp_path, set()).make_room_for("odoo:18.0-20261010")


async def test_an_image_already_here_needs_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service_module.shutil, "disk_usage", lambda _: Usage(100, 98, 2 * 1024**3))
    await service(tmp_path, {"odoo:18.0-20261010"}).make_room_for("odoo:18.0-20261010")
