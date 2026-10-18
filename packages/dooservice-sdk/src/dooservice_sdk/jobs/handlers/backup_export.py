from __future__ import annotations

from uuid import UUID

import msgspec

from dooservice_protocol import BackupExportArgs

from ...backup.incremental.export import BackupExport as Export
from ...errors import BackupFailedError
from ..context import JobContext


class BackupExport:
    """Put together the zip of a backup somebody wants to download."""

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, BackupExportArgs)
        environment = await ctx.sdk.environments.get(UUID(args.environment_id))
        backup = await ctx.sdk.backups.get(UUID(args.backup_id))
        if backup.environment_id != environment.id:
            raise BackupFailedError("that backup is not of this environment")
        await ctx.progress("Putting the download together", 10)
        object_key = await Export(ctx.sdk.backups).export(backup, environment)
        return {"backup_id": args.backup_id, "object_key": object_key}
