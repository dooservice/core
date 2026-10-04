"""Which backups an environment keeps, and which it lets go.

Fixed by the system, not configured by anybody. A customer who calls because
something broke asks for "before the weekend" or "before the month closed", and three
windows — daily, weekly, monthly — answer that without making somebody pick numbers
they have no way to judge.

Nothing here reads a database, opens a socket or looks at the clock. It takes a list
and gives back the ids that survive, which is what makes a policy about dates
testable without inventing ninety days of real backups.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime
import uuid

from dooservice_models import (
    DAILY_BACKUPS_KEPT,
    MANUAL_BACKUPS_KEPT,
    MONTHLY_BACKUPS_KEPT,
    PRE_DEPLOY_BACKUPS_KEPT,
    WEEKLY_BACKUPS_KEPT,
    Backup,
    BackupSource,
    BackupStatus,
)

PURGE_CAPABILITY = "retention/purge"
"""Announced on the heartbeat by agents that understand `latest_only`.

An older agent given the flag ignores it and runs the ordinary policy — harmless, but a
report of what a purge would free would then be a report of something else. So the
orchestrator only sends a purge to an agent that says it can do one.
"""


def taken_at(backup: Backup) -> datetime:
    """When it was taken. The struct carries an ISO string, not a datetime — the
    domain layer loses the type on the way out of the database, and parsing it back
    here is what keeps this module free of one."""
    return datetime.fromisoformat(backup.created_at)


def newest_per_bucket(backups: Iterable[Backup], bucket: Callable[[datetime], object], limit: int) -> set[uuid.UUID]:
    """The newest backup of each of the last `limit` buckets.

    A bucket is a day, a week or a month. Two backups on the same day are one day, and
    the older one is not what anybody would restore — so each bucket keeps one, and
    the count is of buckets rather than of backups.
    """
    kept: dict[object, uuid.UUID] = {}
    for backup in sorted(backups, key=taken_at, reverse=True):
        key = bucket(taken_at(backup))
        if key in kept:
            continue
        if len(kept) == limit:
            break
        kept[key] = backup.id
    return set(kept.values())


def newest(backups: Iterable[Backup], limit: int) -> set[uuid.UUID]:
    return {backup.id for backup in sorted(backups, key=taken_at, reverse=True)[:limit]}


def survivors(backups: Iterable[Backup], protected: set[uuid.UUID], latest_only: bool = False) -> set[uuid.UUID]:
    """Everything worth keeping, out of one environment's backups.

    `protected` are the ones a deployment still points at: retiring one of those
    leaves a revision that claims to be reversible and is not.

    Only `completed` backups are decided about. A `dropped` one has no file left to
    remove, a `failed` one never had one, and an `in_progress` one may be being
    written right now — none of them are this function's business, so none of them
    appear in the answer.

    A backup that falls in several windows is kept once. The Monday backup is both the
    newest of its day and the newest of its week; it is the same object either way,
    and the union says so without anything being copied or promoted.

    `latest_only` is a one-off purge, not a policy: what stays is the newest backup and the
    newest pre-deploy backup, two at most. Deployments older than that last pre-deploy stop
    being reversible — deliberately, it is what the purge is for, and the screen asks for
    a backup before it offers to revert one. The windows fill back up from the next night.
    """
    alive = [backup for backup in backups if backup.status == BackupStatus.COMPLETED]
    scheduled = [backup for backup in alive if backup.source == BackupSource.SCHEDULED]

    if latest_only:
        regular = [backup for backup in alive if backup.source != BackupSource.PRE_DEPLOY]
        pre_deploy = [backup for backup in alive if backup.source == BackupSource.PRE_DEPLOY]
        return newest(regular, 1) | newest(pre_deploy, 1)

    keep = set(protected)
    keep |= newest_per_bucket(scheduled, lambda when: when.date(), DAILY_BACKUPS_KEPT)
    keep |= newest_per_bucket(scheduled, lambda when: when.isocalendar()[:2], WEEKLY_BACKUPS_KEPT)
    keep |= newest_per_bucket(scheduled, lambda when: (when.year, when.month), MONTHLY_BACKUPS_KEPT)
    keep |= newest([b for b in alive if b.source == BackupSource.PRE_DEPLOY], PRE_DEPLOY_BACKUPS_KEPT)
    keep |= newest([b for b in alive if b.source == BackupSource.MANUAL], MANUAL_BACKUPS_KEPT)
    return keep


def retirable(backups: Iterable[Backup], protected: set[uuid.UUID], latest_only: bool = False) -> list[Backup]:
    """The completed backups that the policy lets go, newest first."""
    keep = survivors(backups, protected, latest_only)
    going = [b for b in backups if b.status == BackupStatus.COMPLETED and b.id not in keep]
    return sorted(going, key=taken_at, reverse=True)
