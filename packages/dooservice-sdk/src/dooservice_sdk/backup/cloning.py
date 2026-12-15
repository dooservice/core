"""A backup an environment is cloned from, instead of a dump of it as it is now.

The same file a restore takes: a full backup of the environment being cloned, completed,
here or downloaded from where it is kept, and whole against the fingerprint it was made
with. A backup of the database only has no filestore, so a clone of it would lose every
attachment: only full backups are taken. Nothing is created until the file is checked.
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from dooservice_models import BackupState, BackupType, Environment
from dooservice_protocol import BackupOrigin

from ..errors import CloneFailedError
from .constants import STEP
from .service import BackupService


class ClonedBackup:
    def __init__(self, backups: BackupService) -> None:
        self.backups = backups

    async def file(self, backup_id: str, source: Environment, origin: str = BackupOrigin.ANY) -> tuple[Path, bool]:
        """The checked file of that backup, and whether it was downloaded to get it."""
        backup = await self.backups.get(UUID(backup_id))
        if backup.environment_id != source.id:
            raise CloneFailedError(STEP, "that backup is not of the environment being cloned")
        if backup.status is not BackupState.COMPLETED:
            raise CloneFailedError(STEP, "only a completed backup can be cloned")
        if backup.backup_type is not BackupType.FULL:
            raise CloneFailedError(STEP, "a backup of the database only has no attachments; clone a full one")
        path, fetched = await self.backups.fetch(backup, origin)
        try:
            await self.backups.ensure_whole(path, bool(backup.sha256))
        except Exception:
            if fetched:
                path.unlink(missing_ok=True)
            raise
        return path, fetched
