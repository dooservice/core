"""A restore checks everything it can before it stops anything.

`odoo db load --force` drops the database and the filestore and only then reads the
file, so a backup that is not completed, belongs to another project, is missing or is
damaged is refused while the environment still runs, and a full backup of the
environment as it is comes first.
"""

from __future__ import annotations

from pathlib import Path
import uuid
import zipfile

import pytest

from dooservice_models import (
    Backup,
    BackupState,
    BackupType,
    Environment,
    EnvironmentConfig,
    EnvironmentMode,
    ExecResult,
    StorageType,
)
from dooservice_sdk.backup.service import BackupService
from dooservice_sdk.errors import BackupFailedError, RestoreFailedError

from .offline_docker import OfflineDocker


class FakeDocker(OfflineDocker):
    def __init__(self) -> None:
        super().__init__()
        self.calls: list[str] = []
        self.commands: list[list[str]] = []

    async def stop_container(self, container_id: str, timeout: int = 10) -> None:
        self.calls.append("stop")

    async def start_container(self, container_id: str) -> None:
        self.calls.append("start")

    async def run_ephemeral(
        self,
        image: str,
        command: list[str],
        *,
        env: dict[str, str] | None = None,
        network: str | None = None,
        volumes: dict[str, str] | None = None,
    ) -> ExecResult:
        self.calls.append("run")
        self.commands.append(command)
        return ExecResult(exit_code=0, output="")


class Restorer(BackupService):
    """The real restore, with the safety backup recorded instead of dumped."""

    def __init__(self, docker: FakeDocker, projects_dir: Path, safety_fails: bool = False) -> None:
        super().__init__(docker, projects_dir)
        self.safety_fails = safety_fails
        self.safety_taken = 0

    async def create(self, environment, project_name, **_) -> Backup:
        if self.safety_fails:
            raise BackupFailedError("the database would not dump")
        self.safety_taken += 1
        return a_backup(BackupState.COMPLETED, "safety.zip")


def a_backup(status: BackupState, filename: str, backup_type: BackupType = BackupType.FULL) -> Backup:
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
        id=uuid.uuid4(),
        name="shop",
        project_id=uuid.uuid4(),
        mode=EnvironmentMode.PRODUCTION,
        container_id="odoo-shop",
        config=EnvironmentConfig(pg_db_name="shop"),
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
        await Restorer(docker, tmp_path).restore(a_backup(BackupState.FAILED, "x.zip"), an_environment(), "shop")

    assert docker.calls == []


async def test_another_projects_backup_is_refused(tmp_path: Path) -> None:
    docker = FakeDocker()

    with pytest.raises(RestoreFailedError):
        await Restorer(docker, tmp_path).restore(a_backup(BackupState.COMPLETED, "x.zip"), an_environment(), "blog")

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
            await restorer.restore(a_backup(BackupState.COMPLETED, name), an_environment(), "shop")

    assert docker.calls == []
    assert restorer.safety_taken == 0


async def test_no_safety_backup_no_restore(tmp_path: Path) -> None:
    docker = FakeDocker()
    a_zip(tmp_path / "shop" / "shop" / "backups", "good.zip")

    with pytest.raises(BackupFailedError):
        await Restorer(docker, tmp_path, safety_fails=True).restore(
            a_backup(BackupState.COMPLETED, "good.zip"), an_environment(), "shop"
        )

    assert docker.calls == []


async def test_a_database_only_restore_puts_the_filestore_back(tmp_path: Path) -> None:
    docker = FakeDocker()
    restorer = Restorer(docker, tmp_path)
    a_zip(tmp_path / "shop" / "shop" / "backups", "db.zip")

    safety = await restorer.restore(
        a_backup(BackupState.COMPLETED, "db.zip", BackupType.DATABASE), an_environment(), "shop"
    )

    assert safety is not None
    assert restorer.safety_taken == 1
    assert docker.calls[0] != "stop", "the copy is staged while Odoo runs"
    assert docker.calls[-3:] == ["stop", "run", "start"], "Odoo stops only for the swap"
    scripts = [" ".join(command) for command in docker.commands]
    assert not any("load --force" in script for script in scripts), "nothing is dropped before the copy is in"
    assert any("RENAME TO" in script for script in scripts)
    assert not any("unpack" in script or " take " in script for script in scripts), "its filestore stays"
