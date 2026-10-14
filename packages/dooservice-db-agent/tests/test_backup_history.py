"""Forgetting the backups that no longer have a file.

Retired and failed backups were kept as history. A purge can now delete those records,
and it must delete exactly those: a completed backup is the only description of a file
that exists, and losing its row is losing the backup.
"""

from __future__ import annotations

import uuid

import pytest

from dooservice_db_agent.db import AgentDatabase
from dooservice_db_agent.repositories import BackupRepository
from dooservice_models import Backup, BackupSource, BackupStatus, BackupType, StorageType


@pytest.fixture
async def db():
    await AgentDatabase.init_db("sqlite://:memory:")
    yield
    await AgentDatabase.close_db()


def a_backup(environment_id: uuid.UUID, status: BackupStatus) -> Backup:
    return Backup(
        id=uuid.uuid4(),
        environment_id=environment_id,
        environment_name="acme",
        project_name="acme",
        backup_type=BackupType.FULL,
        storage_type=StorageType.LOCAL,
        filename="acme.zip",
        size_bytes=6 * 1024**3,
        status=status,
        source=BackupSource.SCHEDULED,
    )


async def test_only_records_without_a_file_are_forgotten(db) -> None:
    environment = uuid.uuid4()
    for status in (BackupStatus.COMPLETED, BackupStatus.DROPPED, BackupStatus.DROPPED, BackupStatus.FAILED):
        await BackupRepository.save(a_backup(environment, status))

    assert await BackupRepository.finished(environment) == 3

    forgotten = await BackupRepository.forget_finished(environment)

    left = await BackupRepository.list_for_environment(environment)
    assert forgotten == 3
    assert [backup.status for backup in left] == [BackupStatus.COMPLETED], "the one that exists stays"


async def test_another_environments_history_is_left_alone(db) -> None:
    mine, theirs = uuid.uuid4(), uuid.uuid4()
    await BackupRepository.save(a_backup(mine, BackupStatus.DROPPED))
    await BackupRepository.save(a_backup(theirs, BackupStatus.DROPPED))

    await BackupRepository.forget_finished(mine)

    assert await BackupRepository.finished(theirs) == 1


async def test_a_backup_being_written_is_not_history(db) -> None:
    environment = uuid.uuid4()
    await BackupRepository.save(a_backup(environment, BackupStatus.IN_PROGRESS))

    assert await BackupRepository.forget_finished(environment) == 0
