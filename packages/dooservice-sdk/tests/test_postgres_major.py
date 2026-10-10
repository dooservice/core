"""PostgreSQL is swapped within its major, whatever form the pinned tag has."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

from dooservice_transport.releases import PinnedImage
import pytest

from dooservice_docker import DockerClient
from dooservice_models import ContainerSpec
from dooservice_sdk.bootstrap import Bootstrap
from dooservice_sdk.errors import PostgresMajorChangeError
from dooservice_sdk.platform.infrastructure import InfrastructureUpdate


def update_over(data_major: str, pinned_tag: str) -> InfrastructureUpdate:
    async def run_command(container: str, command: list[str]) -> SimpleNamespace:
        return SimpleNamespace(exit_code=0, output=f"{data_major}\n")

    pinned = PinnedImage(repository="ghcr.io/dooservice/dooservice-postgres", tag=pinned_tag, digest="sha256:0")
    docker = cast("DockerClient", SimpleNamespace(run_command=run_command))
    pins = SimpleNamespace(pinned_infrastructure=lambda component: pinned)
    return InfrastructureUpdate(docker, cast("Bootstrap", SimpleNamespace(pins=pins)))


@pytest.mark.parametrize("tag", ["16", "16.4", "16-20261009-3", "16.4-20261009"])
def test_each_form_of_a_tag_names_its_major(tag: str) -> None:
    assert InfrastructureUpdate.major_of(tag) == "16"


async def test_a_dated_build_of_the_same_major_is_let_through() -> None:
    update = update_over("16", "16-20261009-3")
    await update.check_postgres_major(cast("ContainerSpec", None))


async def test_another_major_still_needs_a_guided_migration() -> None:
    with pytest.raises(PostgresMajorChangeError):
        await update_over("16", "17-20261009-3").check_postgres_major(cast("ContainerSpec", None))
