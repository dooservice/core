"""Which backups an environment keeps, and which it lets go.

Fixed by the system, not configured by anybody. A customer who calls because
something broke asks for "before the weekend" or "before the month closed", and three
windows — daily, weekly, monthly — answer that without making somebody pick numbers
they have no way to judge.

A pre-deploy backup is kept for a time, not by count. It is there to undo a deploy
that went wrong, and it stops being useful as soon as people work on top of the new
code: restoring it a week later would throw that week away. It used to stay until the
next deploy, which on a quiet environment meant for ever.

Nothing here reads a database, opens a socket or looks at the clock: `now` is given.
It takes a list and gives back the ids that survive, which is what makes a policy
about dates testable without inventing ninety days of real backups.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import uuid

from dooservice_models import (
    MANUAL_BACKUPS_KEPT,
    PRE_DEPLOY_BACKUPS_KEPT,
    Backup,
    BackupSource,
    BackupStatus,
)

from .suspicion import Suspicion
from .timeline import Timeline
from .windows import Windows

DEVELOPMENT_MANUAL_BACKUPS_KEPT = 2
PRE_DEPLOY_KEPT = timedelta(hours=24)
DEVELOPMENT_PRE_DEPLOY_KEPT = timedelta(hours=6)
FAILED_DEPLOY_BACKUP_KEPT = timedelta(hours=72)
SUSPICIOUS_KEPT = timedelta(days=7)
GOOD_BACKUPS_FLOOR = 2


@dataclass(frozen=True)
class Retention:
    """The policy for one environment at one moment.

    `failed_deploys` are the pre-deploy backups of deploys that did not finish: somebody
    has to look at those, so they stay three days instead of one.

    In production two good backups always stay, whatever the windows say. That floor is
    what the windows cannot promise when every recent backup is suspicious.
    """

    production: bool
    now: datetime
    failed_deploys: frozenset[uuid.UUID] = field(default_factory=frozenset)

    def survivors(self, backups: Iterable[Backup]) -> set[uuid.UUID]:
        alive = [backup for backup in backups if backup.status == BackupStatus.COMPLETED]
        doubtful = Suspicion.among(alive)
        good = [backup for backup in alive if backup.id not in doubtful]
        keep = Windows.of([backup for backup in good if backup.source == BackupSource.SCHEDULED])
        keep |= Timeline.newest([b for b in good if b.source == BackupSource.MANUAL], self.manual_kept)
        keep |= self.pre_deploys([b for b in alive if b.source == BackupSource.PRE_DEPLOY])
        keep |= {b.id for b in alive if b.id in doubtful and Timeline.age(b, self.now) < SUSPICIOUS_KEPT}
        if self.production:
            keep |= self.floor([b for b in good if b.source != BackupSource.PRE_DEPLOY], keep)
        return keep

    def retirable(self, backups: Iterable[Backup]) -> list[Backup]:
        """The completed backups the policy lets go, newest first."""
        listed = list(backups)
        keep = self.survivors(listed)
        going = [b for b in listed if b.status == BackupStatus.COMPLETED and b.id not in keep]
        return sorted(going, key=Timeline.taken_at, reverse=True)

    @property
    def manual_kept(self) -> int:
        return MANUAL_BACKUPS_KEPT if self.production else DEVELOPMENT_MANUAL_BACKUPS_KEPT

    def pre_deploys(self, backups: list[Backup]) -> set[uuid.UUID]:
        lasts = PRE_DEPLOY_KEPT if self.production else DEVELOPMENT_PRE_DEPLOY_KEPT
        fresh = [backup for backup in backups if Timeline.age(backup, self.now) < lasts]
        failed = {
            backup.id
            for backup in backups
            if backup.id in self.failed_deploys and Timeline.age(backup, self.now) < FAILED_DEPLOY_BACKUP_KEPT
        }
        return Timeline.newest(fresh, PRE_DEPLOY_BACKUPS_KEPT) | failed

    @staticmethod
    def floor(good: list[Backup], keep: set[uuid.UUID]) -> set[uuid.UUID]:
        missing = GOOD_BACKUPS_FLOOR - sum(1 for backup in good if backup.id in keep)
        return Timeline.newest([backup for backup in good if backup.id not in keep], missing)
