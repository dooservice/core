"""The weekly restore test, as the orchestrator asks for it."""

from __future__ import annotations

from uuid import UUID

import msgspec

from dooservice_models import Backup, BackupSource, BackupStatus
from dooservice_protocol import BackupVerifyArgs

from ...backup.suspicion import Suspicion
from ...backup.verification import BackupVerification, Verdict
from ..context import JobContext


class BackupVerify:
    """Answers with the verdict rather than failing the job: a backup that does not
    restore is the finding, and the orchestrator has to read it, not retry it."""

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, BackupVerifyArgs)
        backups = await ctx.sdk.backups.list(UUID(args.environment_id))
        backup = self.chosen(backups, args.backup_id)
        if backup is None:
            return msgspec.to_builtins(Verdict(backup_id="", skipped="no completed backup to test"))
        await ctx.progress("Restoring the backup into a database of its own", 10)
        verification = BackupVerification(ctx.sdk.backups, ctx.sdk.config.postgres.superuser_password)
        try:
            verdict = await verification.verify(backup)
        except Exception as error:
            verdict = Verdict(backup_id=str(backup.id), detail=str(error)[:500] or type(error).__name__)
        return msgspec.to_builtins(verdict)

    @staticmethod
    def chosen(backups: list[Backup], backup_id: str) -> Backup | None:
        if backup_id:
            return next((backup for backup in backups if str(backup.id) == backup_id), None)
        completed = [backup for backup in backups if backup.status == BackupStatus.COMPLETED]
        doubtful = Suspicion.among(completed)
        candidates = [b for b in completed if b.source != BackupSource.PRE_DEPLOY and b.id not in doubtful]
        return max(candidates, key=lambda backup: backup.created_at, default=None)
