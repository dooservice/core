"""Photographing, comparing and testing an environment, as the agent offers them.

Everything here opens a bridge, does one thing with it and closes it. A bridge is a
container: holding one between jobs would mean holding memory and a database connection
for a conversation that may never come back.
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from dooservice_models import ODOO_ADDONS_DIR, ODOO_EXTRA_ADDONS_DIR, ODOO_IMAGE
from dooservice_protocol import SnapshotRef

from ..bridge import BridgeMode, BridgeSession, BridgeSpec
from ..bridge.materialize import materialize
from ..environments import odoo
from .catalog import ConfigCatalog
from .diff import ConfigDiff, DiffBuilder
from .scripts import ScriptReport, ScriptRunner
from .snapshot import ConfigSnapshotReader
from .store import SnapshotRecord, SnapshotStore


class ConfigurationService:
    def __init__(self, docker, environments, store: SnapshotStore, runtime_dir: Path | None = None) -> None:
        self.docker = docker
        self.environments = environments
        self.store = store
        self.runtime_dir = runtime_dir

    async def spec_for(self, environment_id: str, mode: BridgeMode) -> BridgeSpec:
        """A bridge onto an environment, built from what that environment already runs on.

        Same image, same configuration file, same addons, same network — so the models the
        bridge loads are the ones the running server has, and no credential is copied
        anywhere: the file Odoo reads is the file the bridge reads.
        """
        environment = await self.environments.get(UUID(environment_id))
        volumes, _ = await self.environments.odoo_volumes(environment)
        config_dir, addons_dir, extra_dir = "", "", ""
        for host, target in volumes.items():
            mounted = target.split(":", 1)[0]
            if mounted == odoo.ODOO_CONFIG_DIR:
                config_dir = host
            elif mounted == ODOO_ADDONS_DIR:
                addons_dir = host
            elif mounted == ODOO_EXTRA_ADDONS_DIR:
                extra_dir = host
        return BridgeSpec(
            image=f"{ODOO_IMAGE}:{environment.odoo_version}",
            database=environment.config.pg_db_name,
            config_dir=config_dir,
            config_file=odoo.ODOO_CONFIG_FILE,
            mode=mode,
            addons_dir=addons_dir,
            extra_addons_dir=extra_dir,
            owner=environment_id,
            runtime_dir=materialize(self.runtime_dir) if self.runtime_dir else "",
        )

    async def opened(self, environment_id: str, mode: BridgeMode) -> BridgeSession:
        return await BridgeSession.start(self.docker, await self.spec_for(environment_id, mode))

    async def take(self, environment_id: str, purpose: str = "") -> SnapshotRecord:
        bridge = await self.opened(environment_id, BridgeMode.READ)
        try:
            snapshot = await ConfigSnapshotReader(bridge).take()
        finally:
            await bridge.close()
        return self.store.keep(environment_id, snapshot, purpose)

    def difference(self, before: SnapshotRef, after: SnapshotRef) -> ConfigDiff:
        """The operations between two photographs, worked out where they are kept.

        No bridge and no Odoo: two files and a catalogue are enough, which is why a diff
        can be asked for again long after the environment it describes has changed — and
        why the two photographs do not have to be of the same environment. What separates
        a space from production is the same question as what separates an environment
        from itself an hour ago.
        """
        start = self.store.load(before.environment_id, before.snapshot_id)
        end = self.store.load(after.environment_id, after.snapshot_id)
        return DiffBuilder(ConfigCatalog.for_version(end.odoo_version)).between(start, end)

    async def check(self, environment_id: str, script: dict) -> ScriptReport:
        bridge = await self.opened(environment_id, BridgeMode.TEST)
        try:
            return await ScriptRunner(bridge).run(script)
        finally:
            await bridge.close()

    @classmethod
    def rooted_at(cls, docker, environments, data_dir: Path) -> ConfigurationService:
        """Everything the bridge needs under the agent's own directory: photographs, and
        the payload it mounts into each environment's image."""
        return cls(docker, environments, SnapshotStore(data_dir / "snapshots"), data_dir / "bridge")
