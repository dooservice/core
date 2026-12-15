"""The zip Odoo restores, put together from a backup made of a dump and a file list.

Only when somebody downloads one. The dump becomes the plain SQL Odoo's zip carries,
the files come from the environment's filestore, and those it no longer has come from
the bucket into a folder of their own. The zip goes to the bucket beside the backup,
where the orchestrator signs the download, and leaves this disk.
"""

from __future__ import annotations

import asyncio
import shutil
from typing import TYPE_CHECKING

from dooservice_models import Backup, Environment

from ...errors import BackupFailedError
from .archive import BackupArchive
from .packing import OdooZipPack
from .place import BackupPlace
from .remote import FilestoreRemote
from .restoring import FileSources
from .work_files import WorkFiles

if TYPE_CHECKING:
    from ..orchestrated import OrchestratorStorage
    from ..service import BackupService


class BackupExport:
    def __init__(self, backups: BackupService) -> None:
        self.backups = backups

    def storage(self) -> OrchestratorStorage:
        if self.backups.storage is None:
            raise BackupFailedError("this server has no storage to send a download to")
        return self.backups.storage

    async def export(self, backup: Backup, environment: Environment) -> str:
        """Make the zip and send it. Says the key the orchestrator gave it."""
        storage = self.storage()
        path, fetched = await self.backups.fetch(backup)
        work = WorkFiles.of(path.parent, backup.filename)
        files = self.backups.filestore_tools(path.parent)
        try:
            await self.backups.ensure_whole(path, bool(backup.sha256))
            archive = BackupArchive(path)
            manifest = await asyncio.to_thread(archive.manifest)
            await asyncio.to_thread(archive.extract_dump, work.dump)
            plain = await self.backups.postgres_tools.plain(environment, work.dump, work.sql)
            if plain.exit_code != 0:
                raise BackupFailedError(plain.output.strip())
            live, _ = await files.listing(environment, work)
            missing = [digest for digest in manifest.files if digest not in live]
            work.spare.mkdir(exist_ok=True)
            if missing:
                await self.bring(
                    environment, backup, missing, work, FileSources(environment, backup.project_name, manifest.vault)
                )
            await OdooZipPack(files).pack(environment, work, list(manifest.files))
            remote = FilestoreRemote(storage, BackupPlace.of_backup(backup))
            plan = await remote.ask("/exports", {"backup_id": str(backup.id), "file_size": work.export.stat().st_size})
            plan["backup_id"] = str(backup.id)
            if not await storage.upload(work.export, plan, confirm="/exports/complete"):
                raise BackupFailedError("the download could not be sent to storage")
            return str(plan["object_key"])
        finally:
            for leftover in (work.dump, work.sql, work.export):
                leftover.unlink(missing_ok=True)
            shutil.rmtree(work.spare, ignore_errors=True)
            if fetched:
                path.unlink(missing_ok=True)

    async def bring(
        self, environment: Environment, backup: Backup, missing: list[str], work: WorkFiles, sources: FileSources
    ) -> None:
        """Bring from the bucket, into the spare folder, the files the filestore lost."""
        remote = FilestoreRemote(self.storage(), BackupPlace.of_backup(backup))
        files = self.backups.filestore_tools(work.folder)
        for place in await sources.places(remote):
            links = await remote.download_links(place, missing)
            missing, _ = await files.transfer(environment, "get", links, work, files.tools.inside(work.spare))
            if not missing:
                return
        raise BackupFailedError(f"{len(missing)} filestore files could not be brought back from storage")
