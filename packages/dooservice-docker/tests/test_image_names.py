"""A name a platform pinned always points at the pinned digest, whatever happened to it."""

from __future__ import annotations

from dooservice_docker import DockerClient

NAME = "ghcr.io/dooservice/dooservice-odoo:18.0-20261009-0450"
REFERENCE = "ghcr.io/dooservice/dooservice-odoo@sha256:" + "a" * 64


class Daemon(DockerClient):
    """The client with the daemon replaced by names pointing at image ids."""

    def __init__(self, names: dict[str, str]) -> None:
        self.names = names
        self.pulled: list[str] = []
        self.removed: list[str] = []
        self.aliases = lambda: {NAME: REFERENCE}

    async def image_id(self, image: str) -> str:
        return self.names.get(image, "")

    async def pull_image(self, image: str) -> None:
        self.pulled.append(image)
        self.names[image] = "pinned"

    async def tag_image(self, image: str, name: str) -> None:
        self.names[name] = self.names[image]

    async def remove_image(self, image: str) -> bool:
        self.removed.append(image)
        return True


async def test_a_missing_name_is_pulled_by_its_digest_and_named_again() -> None:
    daemon = Daemon({})
    await daemon.ensure_image(NAME)
    assert daemon.pulled == [REFERENCE]
    assert daemon.names[NAME] == "pinned"


async def test_a_name_pointing_elsewhere_is_put_right_and_the_old_image_goes() -> None:
    daemon = Daemon({NAME: "old", REFERENCE: "pinned"})
    await daemon.ensure_image(NAME)
    assert daemon.names[NAME] == "pinned"
    assert daemon.removed == ["old"]


async def test_any_other_image_is_pulled_only_when_missing() -> None:
    daemon = Daemon({"postgres:16": "here"})
    await daemon.ensure_image("postgres:16")
    await daemon.ensure_image("redis:7")
    assert daemon.pulled == ["redis:7"]
