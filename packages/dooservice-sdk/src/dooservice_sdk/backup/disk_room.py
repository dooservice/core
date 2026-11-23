"""Whether a backup fits, asked before it starts writing."""

from __future__ import annotations

from pathlib import Path
import shutil
from uuid import UUID

from dooservice_db_agent import BackupRepository
from dooservice_models import BackupState

from ..errors import BackupFailedError
from .constants import BACKUP_GROWTH, BACKUP_RESERVE_BYTES


class DiskRoom:
    @staticmethod
    async def expected(environment_id: UUID) -> int:
        """The size of its last good backup, a little larger."""
        backups = await BackupRepository.list_for_environment(environment_id)
        done = [backup for backup in backups if backup.status == BackupState.COMPLETED and backup.size_bytes]
        last = max(done, key=lambda backup: backup.created_at, default=None)
        return int(last.size_bytes * BACKUP_GROWTH) if last else 0

    @classmethod
    async def ensure(cls, folder: Path, environment_id: UUID) -> None:
        needed = await cls.expected(environment_id) + BACKUP_RESERVE_BYTES
        free = shutil.disk_usage(folder).free
        if free < needed:
            raise BackupFailedError(
                f"not enough disk for this backup: {free / 1024**3:.1f} GB free, {needed / 1024**3:.1f} GB needed"
            )
