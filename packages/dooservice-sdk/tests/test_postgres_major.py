"""PostgreSQL is swapped within its major, whatever form the pinned tag has."""

from __future__ import annotations

from pathlib import Path

from dooservice_transport.releases import PinnedImage, PlatformImages
import pytest

from dooservice_models import ExecResult
from dooservice_sdk.errors import PostgresMajorChangeError
from dooservice_sdk.platform.pins import ImagePins
from dooservice_sdk.platform.postgres_major import PostgresMajor

from .offline_docker import OfflineDocker


class DataWrittenBy(OfflineDocker):
    """A server whose data directory says which major wrote it."""

    def __init__(self, major: str) -> None:
        super().__init__()
        self.major = major

    async def run_command(
        self, container_id: str, command: list[str], environment: dict[str, str] | None = None
    ) -> ExecResult:
        return ExecResult(exit_code=0, output=f"{self.major}\n")


def check_over(tmp_path: Path, data_major: str, pinned_tag: str) -> PostgresMajor:
    pins = ImagePins(tmp_path)
    pinned = PinnedImage(repository="ghcr.io/dooservice/dooservice-postgres", tag=pinned_tag, digest="sha256:0")
    pins.adopt("1", PlatformImages(infrastructure={"postgres": pinned}))
    return PostgresMajor(DataWrittenBy(data_major), pins)


@pytest.mark.parametrize("tag", ["16", "16.4", "16-20261009-3", "16.4-20261009"])
def test_each_form_of_a_tag_names_its_major(tag: str) -> None:
    assert PostgresMajor.major_of(tag) == "16"


async def test_a_dated_build_of_the_same_major_is_let_through(tmp_path: Path) -> None:
    await check_over(tmp_path, "16", "16-20261009-3").check()


async def test_another_major_still_needs_a_guided_migration(tmp_path: Path) -> None:
    with pytest.raises(PostgresMajorChangeError):
        await check_over(tmp_path, "16", "17-20261009-3").check()
