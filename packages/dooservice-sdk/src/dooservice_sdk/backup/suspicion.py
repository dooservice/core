"""Backups too small to be what they claim to be.

A dump of a database somebody emptied by mistake is a perfectly valid zip, and a policy
that only counts backups keeps it and lets the last good one go. That is how an
environment ended with a newest backup of 2.7 MB and nothing before it: every window
had filled with copies of the empty database.

So a backup far smaller than the one before it, of the same kind, fills no slot. It is
kept for a week so somebody can look at it, and the good ones before it stay.

A database that really did shrink —a purge, an archive moved out— would otherwise stay
suspicious for ever, and its backups would never count. Three in a row of the new size
are taken as the new normal: by then somebody has been told three times.
"""

from __future__ import annotations

from collections.abc import Iterable
import uuid

from dooservice_models import Backup, BackupType
from dooservice_protocol import JUDGED_FROM_BYTES, SUSPICIOUS_RATIO

from .constants import ACCEPTED_AFTER
from .timeline import Timeline


class Suspicion:
    @staticmethod
    def among(backups: Iterable[Backup]) -> set[uuid.UUID]:
        """The ids of the backups that are a tenth or less of the one before them."""
        doubtful: set[uuid.UUID] = set()
        baseline: dict[BackupType, int] = {}
        streak: dict[BackupType, list[uuid.UUID]] = {}
        for backup in sorted(backups, key=Timeline.taken_at):
            kind = backup.backup_type
            previous = baseline.get(kind, 0)
            if previous >= JUDGED_FROM_BYTES and backup.size_bytes < previous * SUSPICIOUS_RATIO:
                run = streak.setdefault(kind, [])
                run.append(backup.id)
                if len(run) < ACCEPTED_AFTER:
                    doubtful.add(backup.id)
                    continue
                doubtful.difference_update(run)
            streak[kind] = []
            baseline[kind] = backup.size_bytes
        return doubtful
