"""A development console sees the project's reading, and cannot change it."""

from __future__ import annotations

from pathlib import Path

import msgspec

from dooservice_models.constants import OPERATOR_BUSINESS
from dooservice_sdk.console.sidecar import OperatorSidecar

from .offline_docker import OfflineDocker
from .test_console_operator import workspace


def test_the_reading_is_mounted_read_only(tmp_path: Path) -> None:
    sidecar = OperatorSidecar(OfflineDocker(), "s1", tmp_path)
    with_reading = msgspec.structs.replace(workspace(None), business_dir=str(tmp_path / "business"))

    assert sidecar.volumes(with_reading)[str(tmp_path / "business")] == {"bind": OPERATOR_BUSINESS, "mode": "ro"}
    assert sidecar.environment(with_reading)["DOOSERVICE_BUSINESS"] == OPERATOR_BUSINESS


def test_without_a_reading_nothing_is_mounted(tmp_path: Path) -> None:
    sidecar = OperatorSidecar(OfflineDocker(), "s1", tmp_path)

    assert OPERATOR_BUSINESS not in [volume["bind"] for volume in sidecar.volumes(workspace(None)).values()]
    assert "DOOSERVICE_BUSINESS" not in sidecar.environment(workspace(None))
