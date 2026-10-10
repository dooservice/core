"""What the hourly round does to an environment's backups besides retention.

An upload that failed used to be final: the backup stayed on the server as its only
copy for good. It is now sent again every round for a day, which covers a provider
that was down for the night and a bucket that was full until somebody raised its cap.
A development pre-deploy was never meant to leave, and is not sent.

And the copies of stored backups kept on this disk for a quick restore are given back
when the disk needs the room.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from dooservice_db_agent import BackupRepository
from dooservice_models import Backup, BackupSource, BackupStatus, Environment, EnvironmentMode, StorageType

from .local_copies import LocalCopies
from .service import BackupService
from .timeline import Timeline

UPLOAD_RETRY_WINDOW = timedelta(hours=24)


class BackupUpkeep:
    def __init__(self, backups: BackupService) -> None:
        self.backups = backups

    async def retry_uploads(self, environment: Environment, project_name: str) -> int:
        """Send again the backups of the last day that stayed on this disk. Says how many went."""
        storage = self.backups.storage
        if storage is None or not storage.configured:
            return 0
        host_dir = self.backups.backups_dir(project_name, environment.name)
        sent = 0
        for backup in await BackupRepository.list_for_environment(environment.id):
            if not self.waiting(backup, environment, host_dir.joinpath(backup.filename).is_file()):
                continue
            filename, storage_type = await self.backups.store(
                backup, environment, host_dir, backup.filename, backup.size_bytes
            )
            if storage_type == StorageType.S3:
                await BackupRepository.update_status(
                    backup.id, BackupStatus.COMPLETED, filename=filename, storage_type=storage_type
                )
                sent += 1
        return sent

    @staticmethod
    def waiting(backup: Backup, environment: Environment, file_is_here: bool) -> bool:
        if backup.status != BackupStatus.COMPLETED or backup.storage_type != StorageType.LOCAL or not file_is_here:
            return False
        if Timeline.age(backup, datetime.now(UTC)) > UPLOAD_RETRY_WINDOW:
            return False
        return backup.source != BackupSource.PRE_DEPLOY or environment.mode == EnvironmentMode.PRODUCTION

    def release_local_copies(self, environment: Environment, project_name: str, backups: list[Backup]) -> int:
        """Drop the files kept here of stored backups when the disk needs the room."""
        host_dir = self.backups.backups_dir(project_name, environment.name)
        if not host_dir.is_dir() or LocalCopies.disk_can_afford(host_dir):
            return 0
        return LocalCopies.release(host_dir, backups)
