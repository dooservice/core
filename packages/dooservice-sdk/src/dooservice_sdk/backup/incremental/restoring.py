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

from dooservice_db_agent import FilestoreBlobRepository
from dooservice_models import Environment
from dooservice_protocol import BackupOrigin

from ...errors import RestoreFailedError
from ..orchestrated import OrchestratorStorage
from .archive import BackupArchive
from .database import PostgresTools
from .filestore import FilestoreTools
from .output import ContainerOutput
from .place import BackupPlace, FilesPlace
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
        origin: str = BackupOrigin.ANY,
    ) -> None:
        """`owner` is the environment the backup is of: its files are under its prefix.

        The dump and the files are put in place side by side while Odoo keeps running; only
        the swap and the prune happen inside `stopped`. `origin` is where the archive came
        from: from the vault, its files are asked of the vault first.
        """
        packed = BackupArchive(archive)
        work = WorkFiles.of(archive.parent, archive.name)
        manifest = await asyncio.to_thread(packed.manifest)
        wanted = list(manifest.files) if manifest.with_filestore else []
        sources = FileSources(owner, project_name, manifest.vault, origin)
        staged, filled = await asyncio.gather(
            self.stage(environment, packed, work, copy),
            self.fill(environment, wanted, sources, work, source),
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
        sources: FileSources,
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
        remote = FilestoreRemote(self.storage, BackupPlace.of(sources.owner, sources.project_name))
        for place in await sources.places(remote):
            links = await remote.download_links(place, missing)
            missing, _ = await self.files.transfer(environment, "get", links, work)
            if not missing:
                return
        raise RestoreFailedError(f"{len(missing)} filestore files could not be brought back from storage")


class FileSources:
    """Where the files of a backup can be brought back from."""

    def __init__(
        self, owner: Environment, project_name: str, vault: FilesPlace | None = None, origin: str = BackupOrigin.ANY
    ) -> None:
        self.owner = owner
        self.project_name = project_name
        self.vault = vault
        self.origin = origin

    async def places(self, remote: FilestoreRemote) -> list[FilesPlace]:
        """Where its files were sent from this server, or where they would go now, and the
        vault's generation last; first when the backup came from the vault, whose reason to
        be is that the others may be gone."""
        known = await FilestoreBlobRepository.destinations(self.owner.id) or (await remote.destinations("")).names
        places = [FilesPlace(name) for name in known]
        if self.vault is None:
            return places
        return [self.vault, *places] if self.origin == BackupOrigin.VAULT else [*places, self.vault]
