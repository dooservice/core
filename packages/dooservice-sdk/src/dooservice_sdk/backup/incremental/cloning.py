"""Filling a new environment from another one without a zip in between.

From a backup made of a dump and a file list, or from the source as it is now: the
dump is restored into the new database, which gets an identity of its own, and the
filestore is copied straight from the source's volume, disk to disk. Files the source
no longer has come from the bucket. The built-in modules are neutralized here; the
environment's own are neutralized once its code is in place, as before.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from dooservice_models import ODOO_ADDONS_MOUNT, Environment
from dooservice_protocol import BackupOrigin

from ...environments.odoo import OdooContainer
from ...errors import CloneFailedError
from .output import ContainerOutput
from .restoring import ArchiveLoad, FileSources
from .work_files import WorkFiles

if TYPE_CHECKING:
    from ...environments.service import EnvironmentService
    from ..service import BackupService


class DirectClone:
    def __init__(self, environments: EnvironmentService, backups: BackupService, host_dir: Path) -> None:
        self.environments = environments
        self.backups = backups
        self.files = backups.filestore_tools(host_dir)
        self.load = ArchiveLoad(backups.postgres_tools, self.files, backups.storage)
        self.host_dir = host_dir

    async def from_archive(
        self,
        target: Environment,
        source: Environment,
        archive: Path,
        project_name: str,
        *,
        neutralize: bool,
        origin: str = BackupOrigin.ANY,
    ) -> None:
        await self.load.into(target, archive, source, project_name, copy=True, source=source, origin=origin)
        if neutralize:
            await self.neutralize(target)

    async def from_source(
        self, target: Environment, source: Environment, project_name: str, *, neutralize: bool
    ) -> None:
        work = WorkFiles(self.host_dir, f"clone-{target.id.hex}")
        postgres = self.backups.postgres_tools
        try:
            dumped, (listing, listed) = await asyncio.gather(
                postgres.dump(source, work.dump), self.files.listing(source, work)
            )
            if dumped.exit_code != 0:
                raise CloneFailedError("dump", dumped.output.strip())
            if listed.exit_code != 0:
                raise CloneFailedError("filestore", ContainerOutput.tail(listed))
            wanted = list(listing)
            loaded, filled = await asyncio.gather(
                postgres.load(target, work.dump, copy=True),
                self.load.fill(target, wanted, FileSources(source, project_name), work, source),
                return_exceptions=True,
            )
        finally:
            work.dump.unlink(missing_ok=True)
        if isinstance(loaded, BaseException):
            raise loaded
        if loaded.exit_code != 0:
            raise CloneFailedError("load", loaded.output.strip())
        if isinstance(filled, BaseException):
            raise filled
        await self.load.prune(target, wanted, work)
        if neutralize:
            await self.neutralize(target)

    async def neutralize(self, target: Environment) -> None:
        addons_dir, addons_paths = await self.environments.addons_mount(target)
        volumes = {str(addons_dir): ODOO_ADDONS_MOUNT} if addons_dir is not None else {}
        result = await self.backups.docker.run_ephemeral(
            image=self.backups.pins.odoo(target.odoo_version),
            command=OdooContainer.build_connected_neutralize_cmd(target, addons_paths),
            network=await self.environments.networks.ensure(target),
            volumes=volumes,
        )
        if result.exit_code != 0:
            raise CloneFailedError("neutralize", ContainerOutput.tail(result))
