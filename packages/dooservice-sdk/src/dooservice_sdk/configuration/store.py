"""Where a photograph is kept, which is the server it was taken on.

A snapshot holds the configuration of a customer's database, so it never travels: it is
written next to that environment's own files and the orchestrator is told only its
identifier, its digest and how big it was. Two of them are needed at once — the one from
when a session opened and the one from when it closed — and the old ones are worth keeping
for a while, because a pass that goes wrong is read afterwards.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
import uuid

import msgspec

from ..errors import SnapshotNotFoundError
from .snapshot import ConfigSnapshot

SNAPSHOTS_KEPT = 20


class SnapshotRecord(msgspec.Struct):
    """What the orchestrator may know about a photograph it will never see."""

    id: str
    environment_id: str
    digest: str
    taken_at: datetime
    odoo_version: str
    record_count: int
    model_count: int
    missing: list[str] = msgspec.field(default_factory=list)
    purpose: str = ""

    @classmethod
    def of(cls, snapshot_id: str, environment_id: str, snapshot: ConfigSnapshot, purpose: str) -> SnapshotRecord:
        return cls(
            id=snapshot_id,
            environment_id=environment_id,
            digest=snapshot.digest,
            taken_at=snapshot.taken_at,
            odoo_version=snapshot.odoo_version,
            record_count=snapshot.records,
            model_count=len(snapshot.models),
            missing=list(snapshot.missing),
            purpose=purpose,
        )


class SnapshotStore:
    def __init__(self, root: Path, kept: int = SNAPSHOTS_KEPT) -> None:
        self.root = root
        self.kept = kept
        self.encoder = msgspec.json.Encoder()
        self.decoder = msgspec.json.Decoder(ConfigSnapshot)

    def folder(self, environment_id: str) -> Path:
        return self.root / environment_id

    def path(self, environment_id: str, snapshot_id: str) -> Path:
        return self.folder(environment_id) / f"{snapshot_id}.json"

    def identifier(self) -> str:
        """Sortable by the moment it was taken, down to the microsecond.

        Two photographs of the same environment can be a fraction of a second apart — the
        one that opens a session and the one that closes an empty one — and with seconds
        alone the tail of the name would decide which looked older. The pruner would then
        throw away the newest.
        """
        return f"{datetime.now(UTC):%Y%m%d%H%M%S%f}-{uuid.uuid4().hex[:8]}"

    def keep(self, environment_id: str, snapshot: ConfigSnapshot, purpose: str = "") -> SnapshotRecord:
        snapshot_id = self.identifier()
        folder = self.folder(environment_id)
        folder.mkdir(parents=True, exist_ok=True)
        self.path(environment_id, snapshot_id).write_bytes(self.encoder.encode(snapshot))
        self.forget_old(environment_id)
        return SnapshotRecord.of(snapshot_id, environment_id, snapshot, purpose)

    def load(self, environment_id: str, snapshot_id: str) -> ConfigSnapshot:
        path = self.path(environment_id, snapshot_id)
        if not path.exists():
            raise SnapshotNotFoundError(environment_id, snapshot_id)
        return self.decoder.decode(path.read_bytes())

    def stored(self, environment_id: str) -> list[str]:
        folder = self.folder(environment_id)
        if not folder.exists():
            return []
        return sorted(path.stem for path in folder.glob("*.json"))

    def forget_old(self, environment_id: str) -> None:
        """Identifiers begin with the moment they were taken, so the oldest sort first."""
        stored = self.stored(environment_id)
        for snapshot_id in stored[: max(len(stored) - self.kept, 0)]:
            self.path(environment_id, snapshot_id).unlink(missing_ok=True)

    def forget_environment(self, environment_id: str) -> None:
        folder = self.folder(environment_id)
        if not folder.exists():
            return
        for path in folder.glob("*.json"):
            path.unlink(missing_ok=True)
        folder.rmdir()
