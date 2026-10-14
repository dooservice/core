"""A clone from a backup takes only a full, completed backup of the environment it clones,
whole against its fingerprint, and leaves nothing behind when the file is refused."""

from __future__ import annotations

from pathlib import Path
import uuid
import zipfile

import msgspec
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
from dooservice_protocol.jobs import BackupOrigin
from dooservice_sdk.backup.cloning import ClonedBackup
from dooservice_sdk.backup.service import BackupService
from dooservice_sdk.errors import CloneFailedError, RestoreFailedError

from .offline_docker import OfflineDocker

SOURCE = Environment(
    id=uuid.uuid4(),
    project_id=uuid.uuid4(),
    name="shop",
    mode=EnvironmentMode.PRODUCTION,
    odoo_version="18.0",
    config=EnvironmentConfig(),
)


def backup(**fields: object) -> Backup:
    taken = Backup(
        id=uuid.uuid4(),
        environment_id=SOURCE.id,
        environment_name="shop",
        project_name="shop",
        backup_type=BackupType.FULL,
        storage_type=StorageType.S3,
        filename="b.zip",
        status=BackupStatus.COMPLETED,
        source=BackupSource.SCHEDULED,
    )
    return msgspec.structs.replace(taken, **fields)


class Kept(BackupService):
    """The backups of a server: one backup, its file downloaded here, whole or not."""

    def __init__(self, tmp_path: Path, chosen: Backup, whole: bool = True) -> None:
        super().__init__(OfflineDocker(), tmp_path)
        self.chosen = chosen
        self.whole = whole
        self.path = tmp_path / "fetched-b.zip"

    async def get(self, backup_id: uuid.UUID) -> Backup:
        return self.chosen

    async def fetch(self, backup: Backup, origin: str = BackupOrigin.ANY) -> tuple[Path, bool]:
        if self.whole:
            with zipfile.ZipFile(self.path, "w") as archive:
                archive.writestr("dump.sql", "-- the night's dump")
        else:
            self.path.write_bytes(b"half a zip")
        return self.path, True


def cloned(kept: Kept) -> ClonedBackup:
    return ClonedBackup(kept)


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

    with pytest.raises(RestoreFailedError, match="not a zip"):
        await cloned(kept).file(str(kept.chosen.id), SOURCE)
    assert not kept.path.exists()
