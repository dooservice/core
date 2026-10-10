"""Backups made up for the retention tests: dated, sized, and nothing else."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import uuid

from dooservice_models import Backup, BackupSource, BackupStatus, BackupType, StorageType
from dooservice_sdk.backup.retention import Retention

NOW = datetime(2026, 8, 26, 3, 0, tzinfo=UTC)
HUNDRED_MB = 100 * 1024 * 1024


def a_backup(
    when: datetime,
    source: BackupSource = BackupSource.SCHEDULED,
    status: BackupStatus = BackupStatus.COMPLETED,
    size: int = HUNDRED_MB,
    kind: BackupType = BackupType.FULL,
) -> Backup:
    return Backup(
        id=uuid.uuid4(),
        environment_id=uuid.uuid4(),
        environment_name="shop",
        project_name="shop",
        backup_type=kind,
        storage_type=StorageType.S3,
        filename=f"shop/{when:%Y%m%dT%H%M}.zip",
        size_bytes=size,
        status=status,
        source=source,
        created_at=when.isoformat(),
    )


def nightly(days: int, until: datetime = NOW, size: int = HUNDRED_MB) -> list[Backup]:
    """One scheduled backup a day, newest first."""
    return [a_backup(until - timedelta(days=offset), size=size) for offset in range(days)]


def a_pre_deploy(hours_ago: float) -> Backup:
    return a_backup(NOW - timedelta(hours=hours_ago), BackupSource.PRE_DEPLOY, kind=BackupType.DATABASE)


def production(failed: frozenset[uuid.UUID] = frozenset()) -> Retention:
    return Retention(production=True, now=NOW, failed_deploys=failed)


def development() -> Retention:
    return Retention(production=False, now=NOW)
