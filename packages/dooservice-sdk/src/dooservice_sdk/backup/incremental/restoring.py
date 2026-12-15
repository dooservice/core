"""Putting a backup made of a dump and a file list into an environment.

The dump is restored beside the real database and the backup's files are added to the
filestore: those already there stay, those `source` has are copied and the rest come from
the bucket. Only when all of that worked does the restored database take the real one's
place and the files added since the backup go. A restore that fails leaves the environment
as it was, so a backup of last week brings back last week's data or changes nothing.
"""

from __future__ import annotations

import asyncio
from contextlib import AbstractAsyncContextManager, nullcontext
import logging
from pathlib import Path
import uuid

from dooservice_db_agent import FilestoreBlobRepository
from dooservice_models import Environment

from ...errors import RestoreFailedError
from ..orchestrated import OrchestratorStorage
from .archive import BackupArchive
from .database import PostgresTools
from .filestore import FilestoreTools
from .output import ContainerOutput
from .place import BackupPlace
from .remote import FilestoreRemote
from .work_files import WorkFiles

log = logging.getLogger(__name__)


class ArchiveLoad:
    def __init__(self, postgres: PostgresTools, files: FilestoreTools, storage: OrchestratorStorage | None) -> None:
        self.postgres = postgres
        self.files = files
        self.storage = storage

    async def into(
        self,
        environment: Environment,
        archive: Path,
        owner: Environment,
        project_name: str,
        *,
        copy: bool = False,
        source: Environment | None = None,
        stopped: AbstractAsyncContextManager[object] | None = None,
    ) -> None:
        """`owner` is the environment the backup is of: its files are under its prefix.

        The dump and the files are put in place side by side while Odoo keeps running; only
        the swap and the prune happen inside `stopped`.
        """
        packed = BackupArchive(archive)
        work = WorkFiles.of(archive.parent, archive.name)
        manifest = await asyncio.to_thread(packed.manifest)
        wanted = list(manifest.files) if manifest.with_filestore else []
        staged, filled = await asyncio.gather(
            self.stage(environment, packed, work, copy),
            self.fill(environment, wanted, owner, project_name, work, source),
            return_exceptions=True,
        )
        for failure in (staged, filled):
            if isinstance(failure, BaseException):
                await self.postgres.discard(environment, archive.parent)
                raise failure
        async with stopped or nullcontext():
            swapped = await self.postgres.swap(environment, archive.parent)
            if swapped.exit_code != 0:
                raise RestoreFailedError(swapped.output.strip())
            await self.prune(environment, wanted, work)

    async def stage(self, environment: Environment, packed: BackupArchive, work: WorkFiles, copy: bool) -> None:
        try:
            await asyncio.to_thread(packed.extract_dump, work.dump)
            staged = await self.postgres.stage(environment, work.dump, copy=copy)
            if staged.exit_code != 0:
                raise RestoreFailedError(staged.output.strip())
        finally:
            work.dump.unlink(missing_ok=True)

    async def prune(self, environment: Environment, wanted: list[str], work: WorkFiles) -> None:
        """Files left over only take room, so failing here does not fail what already worked.
        An empty list says nothing about the files there, so it removes none."""
        if not wanted:
            return
        result = await self.files.prune(environment, wanted, work)
        if result.exit_code != 0:
            log.warning("could not remove the files added since the backup of %s", environment.name)

    async def fill(
        self,
        environment: Environment,
        wanted: list[str],
        owner: Environment,
        project_name: str,
        work: WorkFiles,
        source: Environment | None,
    ) -> None:
        if not wanted:
            return
        missing, result = await self.files.fill(environment, wanted, work, source)
        if result.exit_code != 0:
            raise RestoreFailedError(f"the filestore could not be put back: {ContainerOutput.tail(result)}")
        if not missing:
            return
        if self.storage is None:
            raise RestoreFailedError(f"{len(missing)} filestore files are not on this server")
        remote = FilestoreRemote(self.storage, BackupPlace.of(owner, project_name))
        for destination in await self.places(owner.id, remote):
            links = await remote.download_links(destination, missing)
            missing, _ = await self.files.transfer(environment, "get", links, work)
            if not missing:
                return
        raise RestoreFailedError(f"{len(missing)} filestore files could not be brought back from storage")

    @staticmethod
    async def places(environment_id: uuid.UUID, remote: FilestoreRemote) -> list[str]:
        """Where its files were sent from this server, or where they would go now."""
        known = await FilestoreBlobRepository.destinations(environment_id)
        return known or (await remote.destinations("")).names
