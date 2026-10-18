"""The backups and filestore files of environments this server no longer has.

Deleting an environment leaves its backups where they are, in case it was a mistake.
Nothing can restore or clone from them through the panel any more, and they cost
storage. A month after the last of them was made, every copy goes, and so do the
filestore files under its prefix. The vault's copies expire by themselves.
"""

from __future__ import annotations

from datetime import UTC, datetime
import logging
from typing import TYPE_CHECKING
from uuid import UUID

from dooservice_db_agent import EnvironmentRepository, FilestoreBlobRepository, LeftoverBackupQueries
from dooservice_models import Backup

from .constants import LEFTOVERS_KEPT
from .incremental.collection import BlobCollection
from .incremental.place import BackupPlace
from .timeline import Timeline

if TYPE_CHECKING:
    from .service import BackupService

log = logging.getLogger(__name__)


class LeftoverBackups:
    def __init__(self, backups: BackupService) -> None:
        self.backups = backups

    async def retire(self) -> int:
        """Let go of what is due. Says how many backups went."""
        present = {environment.id for environment in await EnvironmentRepository.list_all()}
        grouped: dict[UUID, list[Backup]] = {}
        for backup in await LeftoverBackupQueries.outside(present):
            grouped.setdefault(backup.environment_id, []).append(backup)
        now = datetime.now(UTC)
        retired = 0
        for found in grouped.values():
            if now - max(Timeline.taken_at(backup) for backup in found) >= LEFTOVERS_KEPT:
                retired += await self.drop_all(found)
        await self.forget_files(present, set(grouped))
        return retired

    async def drop_all(self, found: list[Backup]) -> int:
        dropped = 0
        for backup in found:
            try:
                dropped += int(await self.backups.drop(backup, backup.project_name))
            except Exception:
                log.exception("could not retire backup %s of a deleted environment", backup.id)
        return dropped

    async def forget_files(self, present: set[UUID], still_backed_up: set[UUID]) -> None:
        """The files of a deleted environment whose backups have all gone."""
        for environment_id in await FilestoreBlobRepository.environment_ids() - present - still_backed_up:
            place = await self.place_of(environment_id)
            if place is not None:
                await BlobCollection(self.backups.storage).collect(place, [])

    async def place_of(self, environment_id: UUID) -> BackupPlace | None:
        """Its names, read from any backup it ever had."""
        history = await self.backups.list(environment_id)
        return BackupPlace.of_backup(history[0]) if history else None
