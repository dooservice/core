"""A development console sees the project's brain, and cannot change it."""

from __future__ import annotations

from pathlib import Path

import msgspec

from dooservice_models.constants import OPERATOR_BRAIN
from dooservice_sdk.console.sidecar import OperatorSidecar

from .offline_docker import OfflineDocker
from .test_console_operator import workspace


def test_the_brain_is_mounted_read_only(tmp_path: Path) -> None:
    sidecar = OperatorSidecar(OfflineDocker(), "s1", tmp_path)
    with_brain = msgspec.structs.replace(workspace(None), brain_dir=str(tmp_path / "brain"))

    assert sidecar.volumes(with_brain)[str(tmp_path / "brain")] == {"bind": OPERATOR_BRAIN, "mode": "ro"}
    assert sidecar.environment(with_brain)["DOOSERVICE_BRAIN"] == OPERATOR_BRAIN


def test_without_a_brain_nothing_is_mounted(tmp_path: Path) -> None:
    sidecar = OperatorSidecar(OfflineDocker(), "s1", tmp_path)

    assert OPERATOR_BRAIN not in [volume["bind"] for volume in sidecar.volumes(workspace(None)).values()]
    assert "DOOSERVICE_BRAIN" not in sidecar.environment(workspace(None))
