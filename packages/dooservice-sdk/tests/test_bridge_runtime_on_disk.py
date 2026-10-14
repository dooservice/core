"""The bridge's payload has to exist on the host before Docker can mount it.

This is the failure that got to a customer's server: the agent ships as one binary, the
mount pointed at the source tree that only exists in a checkout, Docker created the empty
directory without complaining, and the bridge died from inside saying `payload.py` does
not exist. So the runtime is written to the agent's own directory and mounted from there.
"""

from __future__ import annotations

from pathlib import Path

from dooservice_models import BRIDGE_DIR
from dooservice_sdk.bridge import BridgeMode, BridgeSession, BridgeSpec
from dooservice_sdk.bridge.constants import RUNTIME_FILES
from dooservice_sdk.bridge.materialize import BridgeRuntime


def test_the_runtime_is_written_where_it_was_asked_for(tmp_path: Path) -> None:
    written = BridgeRuntime.materialize(tmp_path / "bridge")

    assert sorted(file.name for file in Path(written).iterdir()) == sorted(RUNTIME_FILES)
    assert "Command.parse().serve()" in (Path(written) / "payload.py").read_text()


def test_writing_it_again_over_an_older_copy_replaces_it(tmp_path: Path) -> None:
    """An upgraded agent has a new payload; the one on disk is from the version before."""
    target = tmp_path / "bridge"
    BridgeRuntime.materialize(target)
    (target / "payload.py").write_text("# what the previous agent left here\n")

    BridgeRuntime.materialize(target)

    assert "Command.parse().serve()" in (target / "payload.py").read_text()


def test_a_bridge_mounts_the_directory_it_was_given(tmp_path: Path) -> None:
    written = BridgeRuntime.materialize(tmp_path / "bridge")
    spec = BridgeSpec(
        image="odoo:19",
        database="db_1",
        config_dir="/etc/odoo",
        config_file="/etc/odoo/odoo.conf",
        mode=BridgeMode.READ,
        runtime_dir=written,
    )

    mounts = BridgeSession.mounts(spec)

    assert mounts[written] == {"bind": BRIDGE_DIR, "mode": "ro"}


def test_a_bridge_given_nothing_falls_back_to_the_source_tree(tmp_path: Path) -> None:
    """Which is what running from a checkout does, and the only place it is correct."""
    spec = BridgeSpec(
        image="odoo:19",
        database="db_1",
        config_dir="/etc/odoo",
        config_file="/etc/odoo/odoo.conf",
    )

    mounts = BridgeSession.mounts(spec)

    assert BridgeSession.source_runtime_dir() in mounts
    assert (Path(BridgeSession.source_runtime_dir()) / "payload.py").exists()
