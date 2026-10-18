"""Deleting from the bucket the filestore files no kept backup uses.

Every backup marks the files it names as seen at the moment it was made. A file last
seen before the oldest backup still kept is named by none of them, since each of
those is newer, and it goes once it has also gone unseen for two days. The rule can
keep a file longer than needed; it never deletes one a kept backup names.
"""

from __future__ import annotations

from datetime import UTC, datetime
import logging

from dooservice_db_agent import FilestoreBlobRepository
from dooservice_models import Backup, BackupStatus

from ..orchestrated import OrchestratorStorage
from ..timeline import Timeline
from .constants import UNUSED_KEPT
from .place import BackupPlace
from .remote import FilestoreRemote

log = logging.getLogger(__name__)


class BlobCollection:
    def __init__(self, storage: OrchestratorStorage | None) -> None:
        self.storage = storage

    @staticmethod
    def cutoff(backups: list[Backup], now: datetime) -> datetime:
        kept = [Timeline.taken_at(backup) for backup in backups if backup.status == BackupStatus.COMPLETED]
        return min([*kept, now - UNUSED_KEPT])

    async def collect(self, place: BackupPlace, backups: list[Backup]) -> int:
        """Delete what nothing uses any more. Says how many files went."""
        if self.storage is None or not self.storage.configured:
            return 0
        remote = FilestoreRemote(self.storage, place)
        before = self.cutoff(backups, datetime.now(UTC))
        removed = 0
        for destination in await FilestoreBlobRepository.destinations(place.environment_id):
            unused = await FilestoreBlobRepository.unused_since(place.environment_id, destination, before)
            if not unused:
                continue
            gone = await remote.forget(destination, unused)
            await FilestoreBlobRepository.drop(place.environment_id, destination, gone)
            removed += len(gone)
        if removed:
            log.info("Removed %d filestore files no backup of %s uses", removed, place.environment_name)
        return removed
