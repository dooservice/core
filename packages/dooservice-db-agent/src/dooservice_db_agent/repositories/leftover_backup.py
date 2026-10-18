from __future__ import annotations

from uuid import UUID

from dooservice_models import Backup, BackupStatus

from ..models import BackupModel


class LeftoverBackupQueries:
    """Backups still standing of environments this server no longer has."""

    @staticmethod
    async def outside(present: set[UUID]) -> list[Backup]:
        rows = await BackupModel.exclude(status=BackupStatus.DROPPED.value).exclude(environment_id__in=list(present))
        return [row.to_struct() for row in rows]
