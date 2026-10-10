"""Why each backup an environment still has is kept, in the words the panel shows.

The same policy that decides what goes, read the other way round: a nightly backup is
kept as daily, weekly or monthly, often several at once, and every other kind for the
one reason it has. A backup kept for none of them is on its way out.
"""

from __future__ import annotations

from collections.abc import Iterable
import uuid

from dooservice_models import Backup, BackupSource, BackupStatus

from .retention import Retention
from .suspicion import Suspicion
from .timeline import Timeline
from .windows import Windows


class Keeping:
    @staticmethod
    def reasons(policy: Retention, backups: Iterable[Backup]) -> dict[uuid.UUID, list[str]]:
        alive = [backup for backup in backups if backup.status == BackupStatus.COMPLETED]
        doubtful = Suspicion.among(alive)
        good = [backup for backup in alive if backup.id not in doubtful]
        found: dict[uuid.UUID, list[str]] = {backup.id: [] for backup in alive}
        windows = Windows.each([backup for backup in good if backup.source == BackupSource.SCHEDULED])
        for name, kept in windows.items():
            for backup_id in kept:
                found[backup_id].append(name)
        manual = Timeline.newest([b for b in good if b.source == BackupSource.MANUAL], policy.manual_kept)
        pre_deploy = policy.pre_deploys([b for b in alive if b.source == BackupSource.PRE_DEPLOY])
        for backup_id in manual:
            found[backup_id].append("manual")
        for backup_id in pre_deploy:
            found[backup_id].append("pre_deploy")
        survivors = policy.survivors(alive)
        for backup_id in doubtful & survivors:
            found[backup_id].append("suspicious")
        for backup_id, why in found.items():
            if backup_id in survivors and not why:
                why.append("floor")
        return found
