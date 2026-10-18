from __future__ import annotations

from datetime import datetime
from uuid import UUID

from tortoise.functions import Sum

from ..blob_models import FilestoreBlobModel
from ..constants import IN_BATCH


class FilestoreBlobRepository:
    @staticmethod
    async def held(environment_id: UUID, destination: str) -> set[str]:
        rows = await FilestoreBlobModel.filter(environment_id=environment_id, destination=destination).values_list(
            "digest", flat=True
        )
        return {str(digest) for digest in rows}

    @staticmethod
    async def record(environment_id: UUID, destination: str, sizes: dict[str, int], at: datetime) -> None:
        await FilestoreBlobModel.bulk_create(
            [
                FilestoreBlobModel(
                    environment_id=environment_id, destination=destination, digest=digest, size_bytes=size, seen_at=at
                )
                for digest, size in sizes.items()
            ],
            batch_size=IN_BATCH,
            ignore_conflicts=True,
        )

    @staticmethod
    async def seen(environment_id: UUID, destination: str, digests: list[str], at: datetime) -> None:
        for start in range(0, len(digests), IN_BATCH):
            await FilestoreBlobModel.filter(
                environment_id=environment_id, destination=destination, digest__in=digests[start : start + IN_BATCH]
            ).update(seen_at=at)

    @staticmethod
    async def unused_since(environment_id: UUID, destination: str, before: datetime) -> list[str]:
        rows = await FilestoreBlobModel.filter(
            environment_id=environment_id, destination=destination, seen_at__lt=before
        ).values_list("digest", flat=True)
        return [str(digest) for digest in rows]

    @staticmethod
    async def drop(environment_id: UUID, destination: str, digests: list[str]) -> None:
        for start in range(0, len(digests), IN_BATCH):
            await FilestoreBlobModel.filter(
                environment_id=environment_id, destination=destination, digest__in=digests[start : start + IN_BATCH]
            ).delete()

    @staticmethod
    async def destinations(environment_id: UUID) -> list[str]:
        rows = (
            await FilestoreBlobModel.filter(environment_id=environment_id)
            .distinct()
            .values_list("destination", flat=True)
        )
        return sorted({str(name) for name in rows})

    @staticmethod
    async def environment_ids() -> set[UUID]:
        """Every environment this server has sent filestore files of."""
        rows = await FilestoreBlobModel.all().distinct().values_list("environment_id", flat=True)
        return {UUID(str(environment_id)) for environment_id in rows}

    @staticmethod
    async def weight(environment_id: UUID) -> int:
        """What its files weigh in the destination holding the most of them."""
        rows = (
            await FilestoreBlobModel.filter(environment_id=environment_id)
            .group_by("destination")
            .annotate(total=Sum("size_bytes"))
            .values("total")
        )
        return max((int(row["total"] or 0) for row in rows), default=0)
