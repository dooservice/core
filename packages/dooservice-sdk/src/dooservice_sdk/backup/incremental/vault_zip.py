"""The zip the vault keeps of the first nightly backup of a week, when it cannot keep the
backup itself with its files in a generation's folder.

That is a vault that takes no files (one that seals what it keeps), or a week whose files
could not all reach it. This copy is extra. If it cannot be made, the backup is still
stored, and the vault asks again with the next nightly backup.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from dooservice_models import Backup, Environment
from dooservice_protocol import VaultCopy

from ..checksum import Fingerprint
from .place import BackupPlace
from .remote import FilestoreRemote
from .work_files import WorkFiles

if TYPE_CHECKING:
    from ..service import BackupService

log = logging.getLogger(__name__)


class VaultZip:
    def __init__(self, backups: BackupService) -> None:
        self.backups = backups

    async def send(self, backup: Backup, environment: Environment, host_dir: Path) -> bool:
        """Says whether the vault took it."""
        storage = self.backups.storage
        if storage is None:
            return False
        zipped = WorkFiles.of(host_dir, backup.filename).odoo_zip
        try:
            await self.backups.dump_zip(environment, host_dir, zipped.name, with_filestore=True)
            remote = FilestoreRemote(storage, BackupPlace.of_backup(backup))
            sha256 = await Fingerprint.taken(zipped)
            plan = await remote.plan(str(backup.id), zipped.name, zipped.stat().st_size, sha256, VaultCopy.ONLY)
            taken = False
            for entry in plan.uploads:
                entry["backup_id"] = str(backup.id)
                taken = await storage.upload(zipped, entry) or taken
        except Exception:
            log.exception("The vault copy of backup %s could not be made", backup.id)
            return False
        finally:
            zipped.unlink(missing_ok=True)
        return taken
