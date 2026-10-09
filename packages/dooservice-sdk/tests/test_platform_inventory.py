"""Every image of ours on a server says where it stands, and only what is left over goes."""

from __future__ import annotations

from pathlib import Path
from typing import cast

from dooservice_transport.releases import PinnedImage, PlatformImages

from dooservice_docker import DockerClient
from dooservice_sdk.platform.inventory import ImageInventory, ImageStanding
from dooservice_sdk.platform.pins import ImagePins

ODOO = "ghcr.io/dooservice/dooservice-odoo"


class FakeDocker:
    def __init__(self) -> None:
        self.images = {
            "pinned": [f"{ODOO}:18.0-20261010"],
            "previous": [f"{ODOO}:18.0-20261002"],
            "used": [f"{ODOO}:18.0"],
            "left": [f"{ODOO}@sha256:" + "f" * 64],
            "theirs": ["postgres:16"],
        }
        self.removed: list[str] = []

    async def every_image(self) -> dict[str, list[str]]:
        return {image_id: list(names) for image_id, names in self.images.items()}

    async def ids_in_use(self) -> set[str]:
        return {"used", "theirs"}

    async def remove_unused(self, name: str) -> bool:
        self.removed.append(name)
        return True


def pins(tmp_path: Path) -> ImagePins:
    held = ImagePins(tmp_path)
    old = PinnedImage(repository=ODOO, tag="18.0-20261002", digest="sha256:" + "1" * 64)
    new = PinnedImage(repository=ODOO, tag="18.0-20261010", digest="sha256:" + "2" * 64)
    held.adopt("1", PlatformImages(odoo={"18.0": old}))
    held.adopt("2", PlatformImages(odoo={"18.0": new}))
    return held


async def test_each_image_of_ours_says_where_it_stands(tmp_path: Path) -> None:
    rows = await ImageInventory(cast("DockerClient", FakeDocker()), pins(tmp_path)).rows()
    standings = {row.image_id: row.standing for row in rows}
    assert standings == {
        "pinned": ImageStanding.PINNED,
        "previous": ImageStanding.PREVIOUS,
        "used": ImageStanding.IN_USE,
        "left": ImageStanding.LEFT_OVER,
    }


async def test_cleaning_takes_only_what_is_left_over(tmp_path: Path) -> None:
    docker = FakeDocker()
    removed = await ImageInventory(cast("DockerClient", docker), pins(tmp_path)).clean()
    assert [row.image_id for row in removed] == ["left"]
    assert docker.removed == [f"{ODOO}@sha256:" + "f" * 64]


def test_anybody_elses_traefik_is_not_ours_but_the_one_servers_ran_is(tmp_path: Path) -> None:
    inventory = ImageInventory(cast("DockerClient", FakeDocker()), pins(tmp_path))
    assert inventory.ours("traefik:latest")
    assert not inventory.ours("traefik:v3.7.1")
    assert inventory.ours(f"{ODOO}:16.0")


def test_a_repository_is_read_from_a_tag_and_from_a_digest() -> None:
    assert ImageInventory.repository_of("traefik:v3.7.14") == "traefik"
    assert ImageInventory.repository_of(f"{ODOO}@sha256:" + "a" * 64) == ODOO
    assert ImageInventory.repository_of("localhost:5000/odoo") == "localhost:5000/odoo"


def test_the_orchestrator_and_other_apps_of_ours_are_never_the_platforms() -> None:
    inventory = ImageInventory(cast("DockerClient", FakeDocker()), ImagePins())
    assert not inventory.ours("ghcr.io/dooservice/orchestrator:24.29.0")
    assert inventory.ours("ghcr.io/dooservice/dooservice-postgres:16")
