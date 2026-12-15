"""The data of a new environment cloned from another: its database and its filestore.

From a full backup of the source or from the source as it is now. A backup made of a
dump and a file list, and the source itself, are copied directly; a zip backup is
loaded as Odoo loads it. A direct copy that fails is tried once more the old way, a
zip of the source, so a clone never fails for the faster path alone.
"""

from __future__ import annotations

import logging
from pathlib import Path
import uuid

from dooservice_models import Environment
from dooservice_protocol import EnvCloneArgs

from ...backup.cloning import ClonedBackup
from ...backup.incremental.archive import BackupArchive
from ...backup.incremental.cloning import DirectClone
from ...errors import BackupFailedError, CloneFailedError
from ..context import JobContext

log = logging.getLogger(__name__)


class EnvCloneData:
    def __init__(
        self, ctx: JobContext, args: EnvCloneArgs, source: Environment, target: Environment, *, neutralize: bool
    ) -> None:
        """`neutralize` is for a target without code of its own: one with code is neutralized
        once its repository is in."""
        self.ctx = ctx
        self.args = args
        self.source = source
        self.target = target
        self.neutralize = neutralize

    async def copy(self) -> None:
        sdk = self.ctx.sdk
        project = await sdk.projects.get_by_id(self.source.project_id)
        host_dir = sdk.backups.backups_dir(project.name, self.source.name)
        host_dir.mkdir(parents=True, exist_ok=True)
        direct = DirectClone(sdk.environments, sdk.backups, host_dir)
        if self.args.backup_id:
            path, fetched = await ClonedBackup(sdk.backups).file(self.args.backup_id, self.source, self.args.origin)
            try:
                if BackupArchive.holds(path.name):
                    await direct.from_archive(
                        self.target,
                        self.source,
                        path,
                        project.name,
                        neutralize=self.neutralize,
                        origin=self.args.origin,
                    )
                else:
                    await sdk.environments.load_environment_data(
                        self.target, path.parent, path.name, neutralize=self.neutralize
                    )
            finally:
                if fetched:
                    path.unlink(missing_ok=True)
            return
        try:
            await direct.from_source(self.target, self.source, project.name, neutralize=self.neutralize)
        except Exception:
            log.exception("The direct copy of %s failed; copying it through a zip", self.source.name)
            await self.through_zip(host_dir)

    async def through_zip(self, host_dir: Path) -> None:
        sdk = self.ctx.sdk
        filename = f"clone_{uuid.uuid4().hex[:8]}.zip"
        self.ctx.leaving(host_dir / filename)
        try:
            await sdk.backups.dump_zip(self.source, host_dir, filename, with_filestore=True)
        except BackupFailedError as error:
            raise CloneFailedError("dump", str(error)) from error
        await sdk.environments.load_environment_data(self.target, host_dir, filename, neutralize=self.neutralize)
