from __future__ import annotations

import uuid

import msgspec

from dooservice_models import Backup, Environment


class BackupPlace(msgspec.Struct, frozen=True):
    """The environment a backup's files belong to, by what names its prefix.

    Taken from the backup itself, so the files of an environment that no longer exists
    can still be found and deleted.
    """

    environment_id: uuid.UUID
    environment_name: str
    project_name: str

    @classmethod
    def of(cls, environment: Environment, project_name: str) -> BackupPlace:
        return cls(environment.id, environment.name, project_name)

    @classmethod
    def of_backup(cls, backup: Backup) -> BackupPlace:
        return cls(backup.environment_id, backup.environment_name, backup.project_name)


class FilesPlace(msgspec.Struct, frozen=True, omit_defaults=True):
    """A destination holding filestore files. A vault keeps them in a generation's folder,
    named by the date it began, apart from every other generation's."""

    destination: str
    generation: str = ""
