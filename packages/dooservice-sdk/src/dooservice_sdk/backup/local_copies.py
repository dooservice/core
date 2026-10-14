"""The copy of a stored backup that stays on the server's own disk.

The newest nightly backup is the one restored most, and downloading seven gigabytes
back from the bucket is minutes somebody spends waiting. So once it is safely stored
elsewhere, its file stays here too, and the one before it goes.

Only while the disk can afford it. A server with less than a third of its disk free
keeps nothing it does not need: Odoo stops when the disk is full, and a convenience
copy is the first thing to give up.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
import shutil

from dooservice_models import Backup, BackupSource, StorageType

from .constants import FREE_FRACTION_TO_KEEP


class LocalCopies:
    @staticmethod
    def path(host_dir: Path, backup: Backup) -> Path:
        """Where its file is on this server. A stored backup's filename is its object key,
        and the file kept here is named after the last part of it."""
        return host_dir / backup.filename.split("/")[-1]

    @staticmethod
    def disk_can_afford(host_dir: Path) -> bool:
        usage = shutil.disk_usage(host_dir)
        return usage.total > 0 and usage.free / usage.total > FREE_FRACTION_TO_KEEP

    @classmethod
    def worth_keeping(cls, backup: Backup, host_dir: Path) -> bool:
        return backup.source == BackupSource.SCHEDULED and cls.disk_can_afford(host_dir)

    @classmethod
    def release(cls, host_dir: Path, backups: Iterable[Backup], keep: object = None) -> int:
        """Remove the files kept here of stored backups, except `keep`. Says how many went."""
        released = 0
        for backup in backups:
            if backup.storage_type != StorageType.S3 or backup.id == keep:
                continue
            path = cls.path(host_dir, backup)
            if path.is_file():
                path.unlink(missing_ok=True)
                released += 1
        return released
