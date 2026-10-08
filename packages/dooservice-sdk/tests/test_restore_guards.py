"""A restore checks everything it can before it stops anything.

`odoo db load --force` drops the database and the filestore and only then reads the
file, so a backup that is not completed, belongs to another project, is missing or is
damaged is refused while the environment still runs, and a full backup of the
environment as it is comes first.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast
import uuid
import zipfile

import pytest

from dooservice_docker import DockerClient
from dooservice_models import (
    Backup,
    BackupStatus,
    BackupType,
    Environment,
    EnvironmentConfig,
    EnvironmentMode,
    StorageType,
)
from dooservice_sdk.backup.service import BackupService
from dooservice_sdk.errors import BackupFailedError, RestoreFailedError


class Finished:
    exit_code = 0
    output = ""


class FakeDocker:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []

    async def stop_container(self, container_id, **_) -> None:
        self.calls.append(("stop", container_id))

    async def start_container(self, container_id, **_) -> None:
        self.calls.append(("start", container_id))

    async def run_ephemeral(self, image, command, **_) -> Finished:
        self.calls.append(("run", command))
        return Finished()


class Restorer(BackupService):
    """The real restore, with the safety backup recorded instead of dumped."""

    def __init__(self, docker: FakeDocker, projects_dir: Path, safety_fails: bool = False) -> None:
        super().__init__(cast("DockerClient", docker), projects_dir)
        self.safety_fails = safety_fails
        self.safety_taken = 0

    async def create(self, environment, project_name, **_) -> Backup:
        if self.safety_fails:
            raise BackupFailedError("the database would not dump")
        self.safety_taken += 1
        return a_backup(BackupStatus.COMPLETED, "safety.zip")


def a_backup(status: BackupStatus, filename: str, backup_type: BackupType = BackupType.FULL) -> Backup:
    return Backup(
        id=uuid.uuid4(),
        environment_id=uuid.uuid4(),
        environment_name="shop",
        project_name="shop",
        backup_type=backup_type,
        storage_type=StorageType.LOCAL,
        filename=filename,
        status=status,
        created_at="2026-10-05T03:00:00",
    )


def an_environment() -> Environment:
    return Environment(
        id=uuid.uuid4(), name="shop", project_id=uuid.uuid4(), mode=EnvironmentMode.PRODUCTION,
        container_id="odoo-shop", config=EnvironmentConfig(pg_db_name="shop"),
    )


def a_zip(folder: Path, name: str, with_dump: bool = True) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(folder / name, "w") as archive:
        archive.writestr("manifest.json", "{}")
        if with_dump:
            archive.writestr("dump.sql", "select 1;")


async def test_a_backup_that_did_not_complete_is_refused(tmp_path: Path) -> None:
    docker = FakeDocker()

    with pytest.raises(RestoreFailedError):
        await Restorer(docker, tmp_path).restore(a_backup(BackupStatus.FAILED, "x.zip"), an_environment(), "shop")

    assert docker.calls == []


async def test_another_projects_backup_is_refused(tmp_path: Path) -> None:
    docker = FakeDocker()

    with pytest.raises(RestoreFailedError):
        await Restorer(docker, tmp_path).restore(a_backup(BackupStatus.COMPLETED, "x.zip"), an_environment(), "blog")

    assert docker.calls == []


async def test_a_missing_or_damaged_file_is_refused_before_anything_stops(tmp_path: Path) -> None:
    docker = FakeDocker()
    restorer = Restorer(docker, tmp_path)
    folder = tmp_path / "shop" / "shop" / "backups"
    folder.mkdir(parents=True)
    (folder / "broken.zip").write_bytes(b"not a zip")
    a_zip(folder, "empty.zip", with_dump=False)

    for name in ("missing.zip", "broken.zip", "empty.zip"):
        with pytest.raises(RestoreFailedError):
            await restorer.restore(a_backup(BackupStatus.COMPLETED, name), an_environment(), "shop")

    assert docker.calls == []
    assert restorer.safety_taken == 0


async def test_no_safety_backup_no_restore(tmp_path: Path) -> None:
    docker = FakeDocker()
    a_zip(tmp_path / "shop" / "shop" / "backups", "good.zip")

    with pytest.raises(BackupFailedError):
        await Restorer(docker, tmp_path, safety_fails=True).restore(
            a_backup(BackupStatus.COMPLETED, "good.zip"), an_environment(), "shop"
        )

    assert docker.calls == []


async def test_a_database_only_restore_puts_the_filestore_back(tmp_path: Path) -> None:
    docker = FakeDocker()
    restorer = Restorer(docker, tmp_path)
    a_zip(tmp_path / "shop" / "shop" / "backups", "db.zip")

    safety = await restorer.restore(
        a_backup(BackupStatus.COMPLETED, "db.zip", BackupType.DATABASE), an_environment(), "shop"
    )

    assert safety is not None
    assert restorer.safety_taken == 1
    assert [kind for kind, _ in docker.calls] == ["stop", "run", "start"]
    command = docker.calls[1][1]
    assert command[:2] == ["sh", "-c"]
    assert "/filestore/shop" in command[2]
    assert "load --force" in command[2]
