from __future__ import annotations

import uuid

import msgspec

from dooservice_protocol.vocabulary import BackupSource, BackupState, BackupType, StorageType


class Backup(msgspec.Struct):
    id: uuid.UUID
    environment_id: uuid.UUID
    environment_name: str
    project_name: str
    backup_type: BackupType
    storage_type: StorageType
    filename: str  # local filename or S3 object key
    size_bytes: int = 0
    description: str = ""
    status: BackupState = BackupState.COMPLETED
    source: BackupSource = BackupSource.MANUAL
    created_at: str = ""
    sha256: str = ""
    steps: dict[str, float] = msgspec.field(default_factory=dict)
