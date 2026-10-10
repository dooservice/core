"""The backup a deploy takes before it touches anything.

It is there to undo the deploy, so the one that matters is the state just before it.
A backup of this environment finished minutes ago already is that state: two pulls in
a row, or a manual backup somebody took right before deploying, would otherwise dump
the same database twice. One younger than a quarter of an hour is used as it is.

In development it stays on this server. A deploy there happens on every push, the
data matters for a few hours, and none of it was worth a trip to the bucket.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from dooservice_db_agent import BackupRepository
from dooservice_models import Backup, BackupSource, BackupStatus, BackupType, Environment, EnvironmentMode

from .service import BackupService
from .timeline import Timeline

REUSED_WITHIN = timedelta(minutes=15)


class PreDeployBackup:
    def __init__(self, backups: BackupService) -> None:
        self.backups = backups

    async def take(self, environment: Environment, project_name: str, branch: str) -> Backup:
        recent = await self.recent(environment)
        if recent is not None:
            return recent
        commit = (environment.commit or "")[:7] or "—"
        return await self.backups.create(
            environment,
            project_name,
            backup_type=BackupType.DATABASE,
            description=f"pre-deploy · {branch or '?'} @ {commit}",
            source=BackupSource.PRE_DEPLOY,
            offsite=environment.mode == EnvironmentMode.PRODUCTION,
        )

    @staticmethod
    async def recent(environment: Environment) -> Backup | None:
        now = datetime.now(UTC)
        for backup in await BackupRepository.list_for_environment(environment.id):
            finished = backup.status == BackupStatus.COMPLETED and backup.created_at
            if finished and Timeline.age(backup, now) < REUSED_WITHIN:
                return backup
        return None
