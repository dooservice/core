"""A restore takes the file from this disk when it is still here, and only the file that
was made: one that changed since is refused."""

from __future__ import annotations

from pathlib import Path

import pytest

from dooservice_models import StorageType
from dooservice_protocol import BackupOrigin
from dooservice_sdk.backup.checksum import Fingerprint
from dooservice_sdk.errors import RestoreFailedError

from .agent_backups import FakeStorage, backups_folder, saved, service, shop


async def test_a_stored_backup_still_on_this_disk_is_not_downloaded(db, tmp_path: Path) -> None:
    folder = backups_folder(tmp_path)
    (folder / "night.zip").write_bytes(b"the night's zip")
    fingerprint = Fingerprint.of(folder / "night.zip")
    backup = await saved(shop(), StorageType.S3, "org/shop/shop/2026-10/night.zip", sha256=fingerprint)
    storage = FakeStorage()

    path, fetched = await service(tmp_path, storage).fetch(backup)

    assert (path.name, fetched, storage.downloaded) == ("night.zip", False, [])


async def test_a_file_that_changed_since_it_was_made_is_refused(db, tmp_path: Path) -> None:
    (backups_folder(tmp_path) / "night.zip").write_bytes(b"tampered")
    backup = await saved(shop(), StorageType.LOCAL, "night.zip", sha256="0" * 64)

    with pytest.raises(RestoreFailedError, match="fingerprint"):
        await service(tmp_path, FakeStorage()).fetch(backup)


async def test_a_restore_from_the_vault_downloads_beside_the_copy_kept_here(db, tmp_path: Path) -> None:
    folder = backups_folder(tmp_path)
    (folder / "night.zip").write_bytes(b"the night's zip")
    fingerprint = Fingerprint.of(folder / "night.zip")
    backup = await saved(shop(), StorageType.S3, "org/shop/shop/2026-10/night.zip", sha256=fingerprint)
    storage = FakeStorage()

    path, fetched = await service(tmp_path, storage).fetch(backup, BackupOrigin.VAULT)

    assert (path.name, fetched, storage.origins) == ("fetched-night.zip", True, ["vault"])
    assert (folder / "night.zip").is_file()


async def test_a_restore_from_the_server_does_not_download_what_is_not_here(db, tmp_path: Path) -> None:
    backup = await saved(shop(), StorageType.S3, "org/shop/shop/2026-10/night.zip", sha256="0" * 64)
    storage = FakeStorage()

    with pytest.raises(RestoreFailedError, match="keeps no copy"):
        await service(tmp_path, storage).fetch(backup, BackupOrigin.SERVER)

    assert storage.downloaded == []
