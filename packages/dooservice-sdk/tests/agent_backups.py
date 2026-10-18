"""An agent's backups without Docker or an orchestrator: a storage that answers as it is
told, and an environment called shop."""

from __future__ import annotations

from pathlib import Path
import uuid

from dooservice_db_agent.repositories import BackupRepository
from dooservice_models import (
    Backup,
    BackupStatus,
    BackupType,
    Environment,
    EnvironmentConfig,
    EnvironmentMode,
    StorageType,
)
from dooservice_sdk.backup.downloaded import Downloaded
from dooservice_sdk.backup.orchestrated import OrchestratorStorage
from dooservice_sdk.backup.service import BackupService

from .offline_docker import OfflineDocker


class FakeStorage(OrchestratorStorage):
    def __init__(self, uploads: bool = True, forgets: bool = True) -> None:
        super().__init__("https://orchestrator.test", Path("nats.creds"))
        self.uploads = uploads
        self.forgets = forgets
        self.downloaded: list[str] = []
        self.origins: list[str] = []

    @property
    def configured(self) -> bool:
        return True

    async def plan_upload(
        self,
        backup_id: str,
        environment_id: str,
        project_name: str,
        environment_name: str,
        filename: str,
        file_size: int,
        sha256: str = "",
        vault: str = "",
    ) -> list[dict]:
        return [{"destination": "b2", "object_key": f"org/shop/shop/2026-10/{backup_id}.zip"}]

    async def upload(self, local_path: Path, plan: dict, confirm: str = "/uploads/complete") -> bool:
        return self.uploads

    async def forget(self, backup_id: str) -> bool:
        return self.forgets

    async def download(self, backup_id: str, local_path: Path, origin: str = "") -> Downloaded | None:
        self.downloaded.append(backup_id)
        self.origins.append(origin)
        local_path.write_bytes(b"the night's zip")
        return Downloaded()


def service(tmp_path: Path, storage: FakeStorage) -> BackupService:
    return BackupService(OfflineDocker(), tmp_path, storage)


def shop(mode: EnvironmentMode = EnvironmentMode.PRODUCTION) -> Environment:
    return Environment(id=uuid.uuid4(), name="shop", project_id=uuid.uuid4(), mode=mode, config=EnvironmentConfig())


async def saved(environment: Environment, storage: StorageType, filename: str, **fields) -> Backup:
    backup = Backup(
        id=uuid.uuid4(),
        environment_id=environment.id,
        environment_name="shop",
        project_name="shop",
        backup_type=BackupType.FULL,
        storage_type=storage,
        filename=filename,
        status=BackupStatus.COMPLETED,
        **fields,
    )
    await BackupRepository.save(backup)
    return await stored(backup.id)


async def stored(backup_id: uuid.UUID) -> Backup:
    found = await BackupRepository.get(backup_id)
    assert found is not None
    return found


def backups_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "shop" / "shop" / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    return folder
