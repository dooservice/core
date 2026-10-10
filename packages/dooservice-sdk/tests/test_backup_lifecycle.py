"""A backup's life on the agent: sent again when an upload failed, and kept on file
until its copies are really gone."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from dooservice_db_agent.models import BackupModel
from dooservice_models import BackupSource, BackupStatus, EnvironmentMode, StorageType
from dooservice_sdk.backup.upkeep import BackupUpkeep

from .agent_backups import FakeStorage, backups_folder, saved, service, shop, stored


async def test_a_retired_backup_stays_on_file_when_its_copies_could_not_go(db, tmp_path: Path) -> None:
    environment = shop()
    backup = await saved(environment, StorageType.S3, "org/shop/shop/2026-10/a.zip")

    assert await service(tmp_path, FakeStorage(forgets=False)).drop(backup, "shop") is False
    assert (await stored(backup.id)).status == BackupStatus.COMPLETED

    assert await service(tmp_path, FakeStorage()).drop(backup, "shop") is True
    assert (await stored(backup.id)).status == BackupStatus.DROPPED


async def test_an_upload_that_failed_is_sent_again_within_the_day(db, tmp_path: Path) -> None:
    environment = shop()
    folder = backups_folder(tmp_path)
    (folder / "today.zip").write_bytes(b"zip")
    (folder / "old.zip").write_bytes(b"zip")
    today = await saved(environment, StorageType.LOCAL, "today.zip")
    old = await saved(environment, StorageType.LOCAL, "old.zip")
    await BackupModel.filter(id=old.id).update(created_at=datetime.now(UTC) - timedelta(days=2))

    sent = await BackupUpkeep(service(tmp_path, FakeStorage())).retry_uploads(environment, "shop")

    assert sent == 1
    assert (await stored(today.id)).storage_type == StorageType.S3
    assert (await stored(old.id)).storage_type == StorageType.LOCAL


async def test_a_development_pre_deploy_is_never_sent(db, tmp_path: Path) -> None:
    environment = shop(EnvironmentMode.DEVELOPMENT)
    (backups_folder(tmp_path) / "pre.zip").write_bytes(b"zip")
    await saved(environment, StorageType.LOCAL, "pre.zip", source=BackupSource.PRE_DEPLOY)

    assert await BackupUpkeep(service(tmp_path, FakeStorage())).retry_uploads(environment, "shop") == 0
