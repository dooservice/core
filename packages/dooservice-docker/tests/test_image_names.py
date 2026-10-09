"""A pinned image is pulled by its name and kept only when it is the digest the platform signed."""

from __future__ import annotations

from dooservice_docker import DockerClient
from dooservice_docker.errors import ImagePullFailedError

NAME = "ghcr.io/dooservice/dooservice-odoo:18.0-20261009-0718"
REFERENCE = "ghcr.io/dooservice/dooservice-odoo@sha256:" + "a" * 64


class Daemon(DockerClient):
    """The client with the daemon replaced by names pointing at digests, and a registry
    where each name holds the digest given, or is missing."""

    def __init__(self, registry: dict[str, str], here: dict[str, str] | None = None) -> None:
        self.registry = registry
        self.here = dict(here or {})
        self.pulled: list[str] = []
        self.removed: list[str] = []
        self.used: set[str] = set()
        self.aliases = lambda: {NAME: REFERENCE}

    async def in_use(self, image: str) -> bool:
        return image in self.used

    async def image_id(self, image: str) -> str:
        return self.here.get(image, "")

    async def carries(self, name: str, reference: str) -> bool:
        return self.here.get(name) == reference.partition("@")[2]

    async def pull_image(self, image: str) -> None:
        self.pulled.append(image)
        if "@" in image:
            self.here[image] = image.partition("@")[2]
        elif image in self.registry:
            self.here[image] = self.registry[image]
        else:
            raise ImagePullFailedError(image, "manifest unknown")

    async def tag_image(self, image: str, name: str) -> None:
        self.here[name] = self.here[image]

    async def remove_image(self, image: str) -> bool:
        self.removed.append(image)
        return True


async def test_a_pinned_image_comes_by_its_name_and_nothing_else() -> None:
    daemon = Daemon({NAME: "sha256:" + "a" * 64})
    await daemon.ensure_image(NAME)
    assert daemon.pulled == [NAME]


async def test_a_name_moved_in_the_registry_is_put_back_on_the_signed_digest() -> None:
    daemon = Daemon({NAME: "sha256:" + "b" * 64})
    await daemon.ensure_image(NAME)
    assert daemon.pulled == [NAME, REFERENCE]
    assert daemon.here[NAME] == "sha256:" + "a" * 64


async def test_a_name_no_registry_has_is_given_to_the_digest() -> None:
    daemon = Daemon({})
    await daemon.ensure_image(NAME)
    assert daemon.pulled == [NAME, REFERENCE]
    assert daemon.here[NAME] == "sha256:" + "a" * 64


async def test_a_name_pointing_elsewhere_here_is_put_right_and_the_old_image_goes() -> None:
    daemon = Daemon({NAME: "sha256:" + "a" * 64}, here={NAME: "old"})
    await daemon.ensure_image(NAME)
    assert daemon.here[NAME] == "sha256:" + "a" * 64
    assert daemon.removed == ["old"]


async def test_any_other_image_is_pulled_only_when_missing() -> None:
    daemon = Daemon({"redis:7": "sha256:r"}, here={"postgres:16": "here"})
    await daemon.ensure_image("postgres:16")
    await daemon.ensure_image("redis:7")
    assert daemon.pulled == ["redis:7"]


async def test_an_image_a_container_still_runs_keeps_its_name() -> None:
    daemon = Daemon({NAME: "sha256:" + "a" * 64}, here={NAME: "old"})
    daemon.used = {"old"}
    await daemon.ensure_image(NAME)
    assert daemon.here[NAME] == "sha256:" + "a" * 64
    assert daemon.removed == []
    assert not await daemon.remove_unused("old")


def test_the_revision_a_person_reads_comes_from_the_name_and_never_from_a_digest() -> None:
    assert DockerClient.tag_of("ghcr.io/dooservice/dooservice-postgres:16-20261010") == "16-20261010"
    assert DockerClient.tag_of("traefik:v3.7.14") == "v3.7.14"
    assert DockerClient.tag_of(REFERENCE) == ""
    assert DockerClient.tag_of("sha256:" + "a" * 64) == ""
    assert DockerClient.tag_of("localhost:5000/odoo") == ""
