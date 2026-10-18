"""Putting a backup made of a dump and a file list into an environment.

The database is dropped and restored from the dump. The filestore is then made to hold
exactly the files the backup names: those already there stay, those `source` has are
copied, those added since the backup are removed, and the rest come from the bucket.
So a backup of last week brings back last week's files and no others.
"""

from __future__ import annotations

import asyncio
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
    ) -> None:
        """`owner` is the environment the backup is of: its files are under its prefix."""
        packed = BackupArchive(archive)
        work = WorkFiles.of(archive.parent, archive.name)
        manifest = await asyncio.to_thread(packed.manifest)
        try:
            await asyncio.to_thread(packed.extract_dump, work.dump)
            loaded = await self.postgres.load(environment, work.dump, copy=copy)
            if loaded.exit_code != 0:
                raise RestoreFailedError(loaded.output.strip())
        finally:
            work.dump.unlink(missing_ok=True)
        if manifest.with_filestore:
            await self.fill(environment, list(manifest.files), owner, project_name, work, source)

    async def fill(
        self,
        environment: Environment,
        wanted: list[str],
        owner: Environment,
        project_name: str,
        work: WorkFiles,
        source: Environment | None,
    ) -> None:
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
