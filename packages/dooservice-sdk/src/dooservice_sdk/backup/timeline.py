"""Reading when a backup was taken, and picking the newest of a few.

The struct carries an ISO string, not a datetime — the domain layer loses the type on
the way out of the database — so every rule about age starts by parsing it back. A
string written before the database kept a time zone is read as UTC, which is what the
agent has always stored.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
import uuid

from dooservice_models import Backup


class Timeline:
    @staticmethod
    def taken_at(backup: Backup) -> datetime:
        moment = datetime.fromisoformat(backup.created_at)
        return moment if moment.tzinfo else moment.replace(tzinfo=UTC)

    @classmethod
    def age(cls, backup: Backup, now: datetime) -> timedelta:
        return now - cls.taken_at(backup)

    @classmethod
    def newest(cls, backups: Iterable[Backup], limit: int) -> set[uuid.UUID]:
        return {backup.id for backup in sorted(backups, key=cls.taken_at, reverse=True)[: max(limit, 0)]}
