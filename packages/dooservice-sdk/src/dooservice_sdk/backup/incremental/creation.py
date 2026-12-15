"""Making a backup as a dump of the database and the list of filestore files it uses.

The files themselves go to the bucket once, on the first backup that sees them; every
later backup only names them. Anything that keeps a backup from being made this way
raises `IncrementalUnavailableError` before the backup is recorded as stored, and the
caller makes it as a zip, as every backup was made before.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path

from dooservice_models import Backup, BackupType, Environment

from ...errors import BackupFailedError
from ..clock import StepClock
from ..orchestrated import OrchestratorStorage
from .archive import BackupArchive
from .constants import MANIFEST_FORMAT
from .database import PostgresTools
from .errors import IncrementalUnavailableError
from .filestore import FilestoreTools
from .manifest import Manifest
from .output import ContainerOutput
from .place import BackupPlace
from .remote import FilestorePlan, FilestoreRemote
from .shipping import BlobShipping
from .vault_files import VaultShipping, VaultStep
from .work_files import WorkFiles


class IncrementalBackup:
    def __init__(self, postgres: PostgresTools, files: FilestoreTools, storage: OrchestratorStorage) -> None:
        self.postgres = postgres
        self.files = files
        self.storage = storage

    async def make(
        self, backup: Backup, environment: Environment, host_dir: Path, clock: StepClock
    ) -> tuple[Path, VaultStep]:
        """Dump, send the new files and pack the archive. Says where the archive is, and
        what the vault gets of this backup."""
        remote = FilestoreRemote(self.storage, BackupPlace.of_backup(backup))
        with clock.step("plan"):
            plan = await self.plan(remote, backup.filename)
        work = WorkFiles.of(host_dir, backup.filename)
        full = backup.backup_type == BackupType.FULL
        at = datetime.now(UTC)
        try:
            with clock.step("dump"):
                listing = await self.capture(environment, work, full)
            with clock.step("files"):
                await BlobShipping(self.files, remote, environment, work).ship(listing, plan.names, at)
            vault = await self.vault(plan, listing, VaultShipping(self.files, remote, environment, work), clock)
            manifest = Manifest(
                format=MANIFEST_FORMAT,
                odoo_version=environment.odoo_version,
                database=environment.config.pg_db_name,
                with_filestore=full,
                files=listing,
                vault=plan.vault_files if vault == VaultStep.WITH_FILES else None,
            )
            with clock.step("pack"):
                backup.sha256 = await asyncio.to_thread(BackupArchive(work.archive).write, manifest, work.dump)
        except BaseException:
            work.archive.unlink(missing_ok=True)
            raise
        finally:
            work.dump.unlink(missing_ok=True)
        return work.archive, vault

    @staticmethod
    async def vault(
        plan: FilestorePlan, listing: dict[str, int], shipping: VaultShipping, clock: StepClock
    ) -> VaultStep:
        """The zip when the vault does not take files, or when its files could not all go."""
        if plan.vault_files is None:
            return VaultStep.ZIP if plan.vault_due else VaultStep.NONE
        with clock.step("vault"):
            sent = await shipping.ship(listing, plan.vault_files)
        return VaultStep.WITH_FILES if sent else VaultStep.ZIP

    @staticmethod
    async def plan(remote: FilestoreRemote, filename: str) -> FilestorePlan:
        try:
            plan = await remote.destinations(filename)
        except Exception as error:
            raise IncrementalUnavailableError(f"the orchestrator signs no filestore files: {error}") from error
        if not plan.names:
            raise IncrementalUnavailableError("no destination takes filestore files")
        return plan

    async def capture(self, environment: Environment, work: WorkFiles, full: bool) -> dict[str, int]:
        """The dump, then the file list. In that order: a file is written before the row
        that names it is committed, so every file the dump names is already on disk
        when the listing starts."""
        dumped = await self.postgres.dump(environment, work.dump)
        if dumped.exit_code != 0:
            raise BackupFailedError(dumped.output.strip())
        if not full:
            return {}
        listing, result = await self.files.listing(environment, work)
        if result.exit_code != 0:
            raise IncrementalUnavailableError(f"the filestore could not be listed: {ContainerOutput.tail(result)}")
        return listing
