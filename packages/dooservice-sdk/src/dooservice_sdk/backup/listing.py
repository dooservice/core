"""An environment's backups as the panel lists them: each with why it is kept and
whether its file is on this server, which only this server can tell."""

from __future__ import annotations

from uuid import UUID

import msgspec

from dooservice_db_agent import BackupRepository
from dooservice_models import Backup
from dooservice_protocol import BackupsReply, ListedBackup

from .keeping import Keeping
from .local_copies import LocalCopies
from .service import BackupService


class BackupListing:
    def __init__(self, backups: BackupService) -> None:
        self.backups = backups

    async def reply(self, environment_id: UUID) -> BackupsReply:
        listed = await BackupRepository.list_for_environment(environment_id)
        reasons = Keeping.reasons(await self.backups.policy(environment_id), listed)
        return BackupsReply(
            [
                msgspec.structs.replace(
                    msgspec.convert(backup, ListedBackup, from_attributes=True),
                    kept_as=reasons.get(backup.id, []),
                    on_server=self.on_server(backup),
                )
                for backup in listed
            ]
        )

    def on_server(self, backup: Backup) -> bool:
        host_dir = self.backups.backups_dir(backup.project_name, backup.environment_name)
        return LocalCopies.path(host_dir, backup).is_file()
