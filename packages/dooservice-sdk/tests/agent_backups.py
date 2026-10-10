"""An agent's backups without Docker or an orchestrator: a storage that answers as it is
told, and an environment called shop."""

from __future__ import annotations

from pathlib import Path
from typing import cast
import uuid

from dooservice_db_agent.repositories import BackupRepository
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
from dooservice_sdk.backup.orchestrated import OrchestratorStorage
from dooservice_sdk.backup.service import BackupService


class FakeStorage:
    configured = True

    def __init__(self, uploads: bool = True, forgets: bool = True) -> None:
        self.uploads = uploads
        self.forgets = forgets
        self.downloaded: list[str] = []
        self.origins: list[str] = []

    async def plan_upload(self, backup_id, *_) -> list[dict]:
        return [{"destination": "b2", "object_key": f"org/shop/shop/2026-10/{backup_id}.zip"}]

    async def upload(self, path, plan) -> bool:
        return self.uploads

    async def forget(self, backup_id) -> bool:
        return self.forgets

    async def download(self, backup_id, path, origin="") -> bool:
        self.downloaded.append(backup_id)
        self.origins.append(origin)
        Path(path).write_bytes(b"the night's zip")
        return True


def service(tmp_path: Path, storage: FakeStorage) -> BackupService:
    return BackupService(cast("DockerClient", None), tmp_path, cast("OrchestratorStorage", storage))


def shop(mode: EnvironmentMode = EnvironmentMode.PRODUCTION) -> Environment:
    return Environment(id=uuid.uuid4(), name="shop", project_id=uuid.uuid4(), mode=mode, config=EnvironmentConfig())


async def saved(environment: Environment, storage: StorageType, filename: str, **fields) -> Backup:
    backup = Backup(
        id=uuid.uuid4(), environment_id=environment.id, environment_name="shop", project_name="shop",
        backup_type=BackupType.FULL, storage_type=storage, filename=filename, status=BackupStatus.COMPLETED,
        **fields,
    )
    await BackupRepository.save(backup)
    return cast("Backup", await BackupRepository.get(backup.id))


async def stored(backup_id: uuid.UUID) -> Backup:
    return cast("Backup", await BackupRepository.get(backup_id))


def backups_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "shop" / "shop" / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    return folder
