"""A clone from a backup takes only a full, completed backup of the environment it clones,
whole against its fingerprint, and leaves nothing behind when the file is refused."""

from __future__ import annotations

from pathlib import Path
from typing import cast
import uuid

import pytest

from dooservice_models import (
    Backup,
    BackupSource,
    BackupStatus,
    BackupType,
    Environment,
    EnvironmentConfig,
    EnvironmentMode,
    StorageType,
)
from dooservice_sdk.backup.cloning import ClonedBackup
from dooservice_sdk.backup.service import BackupService
from dooservice_sdk.errors import CloneFailedError

SOURCE = Environment(
    id=uuid.uuid4(),
    project_id=uuid.uuid4(),
    name="shop",
    mode=EnvironmentMode.PRODUCTION,
    odoo_version="18.0",
    config=EnvironmentConfig(),
)


def backup(**fields: object) -> Backup:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "environment_id": SOURCE.id,
        "environment_name": "shop",
        "project_name": "shop",
        "backup_type": BackupType.FULL,
        "storage_type": StorageType.S3,
        "filename": "b.zip",
        "status": BackupStatus.COMPLETED,
        "source": BackupSource.SCHEDULED,
    }
    return Backup(**{**defaults, **fields})  # type: ignore[arg-type]


class Kept:
    """The backups of a server: one backup, its file downloaded here, whole or not."""

    def __init__(self, tmp_path: Path, chosen: Backup, whole: bool = True) -> None:
        self.chosen = chosen
        self.whole = whole
        self.path = tmp_path / "fetched-b.zip"

    async def get(self, backup_id: uuid.UUID) -> Backup:
        return self.chosen

    async def fetch(self, chosen: Backup, origin: str = "") -> tuple[Path, bool]:
        self.path.write_bytes(b"zip")
        return self.path, True

    def ensure_whole(self, path: Path) -> None:
        if not self.whole:
            raise CloneFailedError("backup", "the file does not match its fingerprint")


def cloned(kept: Kept) -> ClonedBackup:
    return ClonedBackup(cast("BackupService", kept))


async def test_a_full_backup_of_the_source_is_taken(tmp_path: Path) -> None:
    kept = Kept(tmp_path, backup())

    path, fetched = await cloned(kept).file(str(kept.chosen.id), SOURCE)

    assert (path, fetched) == (kept.path, True)


@pytest.mark.parametrize(
    ("chosen", "reason"),
    [
        (backup(environment_id=uuid.uuid4()), "not of the environment"),
        (backup(status=BackupStatus.FAILED), "only a completed backup"),
        (backup(backup_type=BackupType.DATABASE), "no attachments"),
    ],
)
async def test_a_backup_that_cannot_make_the_clone_is_refused_before_anything(
    tmp_path: Path, chosen: Backup, reason: str
) -> None:
    kept = Kept(tmp_path, chosen)

    with pytest.raises(CloneFailedError, match=reason):
        await cloned(kept).file(str(chosen.id), SOURCE)
    assert not kept.path.exists()


async def test_a_downloaded_file_that_is_not_whole_is_removed(tmp_path: Path) -> None:
    kept = Kept(tmp_path, backup(), whole=False)

    with pytest.raises(CloneFailedError, match="fingerprint"):
        await cloned(kept).file(str(kept.chosen.id), SOURCE)
    assert not kept.path.exists()
