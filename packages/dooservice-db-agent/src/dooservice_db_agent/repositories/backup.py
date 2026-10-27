from __future__ import annotations

from uuid import UUID

from tortoise.functions import Sum

from dooservice_models import Backup, BackupStatus, StorageType

from ..models import BackupModel


class BackupRepository:
    @staticmethod
    async def save(backup: Backup) -> None:
        await BackupModel.create(
            id=backup.id,
            environment_id=backup.environment_id,
            environment_name=backup.environment_name,
            project_name=backup.project_name,
            backup_type=backup.backup_type.value,
            storage_type=backup.storage_type.value,
            filename=backup.filename,
            size_bytes=backup.size_bytes,
            description=backup.description,
            status=backup.status.value,
            source=backup.source.value,
            sha256=backup.sha256,
        )

    @staticmethod
    async def update_status(
        backup_id: UUID,
        status: BackupStatus,
        *,
        filename: str | None = None,
        size_bytes: int | None = None,
        storage_type: StorageType | None = None,
        sha256: str | None = None,
    ) -> None:
        updates: dict = {"status": status.value}
        if sha256 is not None:
            updates["sha256"] = sha256
        if filename is not None:
            updates["filename"] = filename
        if size_bytes is not None:
            updates["size_bytes"] = size_bytes
        if storage_type is not None:
            updates["storage_type"] = storage_type.value
        await BackupModel.filter(id=backup_id).update(**updates)

    @staticmethod
    async def get(backup_id: UUID) -> Backup | None:
        row = await BackupModel.get_or_none(id=backup_id)
        return row.to_struct() if row else None

    @staticmethod
    async def list_for_environment(environment_id: UUID) -> list[Backup]:
        rows = await BackupModel.filter(environment_id=environment_id).order_by("-created_at")
        return [r.to_struct() for r in rows]

    @staticmethod
    async def finished(environment_id: UUID) -> int:
        """How many records of this environment describe a backup with no file left."""
        return await BackupModel.filter(
            environment_id=environment_id,
            status__in=[BackupStatus.DROPPED.value, BackupStatus.FAILED.value],
        ).count()

    @staticmethod
    async def forget_finished(environment_id: UUID) -> int:
        """Delete the records of backups that no longer have a file: retired or failed.

        They were kept as history, and history nobody reads is rows somebody has to
        read past. What is left describes exactly what exists.
        """
        return await BackupModel.filter(
            environment_id=environment_id,
            status__in=[BackupStatus.DROPPED.value, BackupStatus.FAILED.value],
        ).delete()

    @staticmethod
    async def mark_dropped(backup_id: UUID) -> None:
        await BackupModel.filter(id=backup_id).update(status=BackupStatus.DROPPED.value)

    @staticmethod
    async def get_latest_finished() -> Backup | None:
        """The newest backup that ended, well or not: one still running has not failed."""
        finished = (BackupStatus.COMPLETED.value, BackupStatus.FAILED.value)
        row = await BackupModel.filter(status__in=finished).order_by("-created_at").first()
        return row.to_struct() if row else None

    @staticmethod
    async def delete(backup_id: UUID) -> None:
        await BackupModel.filter(id=backup_id).delete()

    @staticmethod
    async def bytes_by_storage(environment_id: UUID) -> dict[str, int]:
        """What this environment's backups occupy, per place they are kept.

        Every completed copy counts at full size, because that is what it costs:
        three copies of a 6 GB database are 18 GB of somebody's disk. Counts what
        exists — one copy counts as one, and nothing needs configuring the day there
        are three.
        """
        rows = (
            await BackupModel.filter(environment_id=environment_id, status=BackupStatus.COMPLETED.value)
            .group_by("storage_type")
            .annotate(total=Sum("size_bytes"))
            .values("storage_type", "total")
        )
        return {row["storage_type"]: int(row["total"] or 0) for row in rows}
