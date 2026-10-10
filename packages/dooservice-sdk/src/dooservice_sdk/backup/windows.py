"""The three windows the nightly backups are kept in: a week of days, a month of weeks
and a quarter of months, which is what somebody asks for when they call about something
that broke on Friday.

A backup that falls in several windows is kept once. The Monday backup is both the
newest of its day and the newest of its week; it is the same object either way.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime
import uuid

from dooservice_models import DAILY_BACKUPS_KEPT, MONTHLY_BACKUPS_KEPT, WEEKLY_BACKUPS_KEPT, Backup

from .timeline import Timeline


class Windows:
    @classmethod
    def of(cls, scheduled: list[Backup]) -> set[uuid.UUID]:
        return set().union(*cls.each(scheduled).values())

    @classmethod
    def each(cls, scheduled: list[Backup]) -> dict[str, set[uuid.UUID]]:
        """What each window keeps, by its name, for saying why a backup is still there."""
        return {
            "daily": cls.newest_per_bucket(scheduled, lambda when: when.date(), DAILY_BACKUPS_KEPT),
            "weekly": cls.newest_per_bucket(scheduled, lambda when: when.isocalendar()[:2], WEEKLY_BACKUPS_KEPT),
            "monthly": cls.newest_per_bucket(scheduled, lambda when: (when.year, when.month), MONTHLY_BACKUPS_KEPT),
        }

    @staticmethod
    def newest_per_bucket(
        backups: Iterable[Backup], bucket: Callable[[datetime], object], limit: int
    ) -> set[uuid.UUID]:
        """The newest backup of each of the last `limit` buckets. Two backups on the same
        day are one day, and the older one is not what anybody would restore."""
        kept: dict[object, uuid.UUID] = {}
        for backup in sorted(backups, key=Timeline.taken_at, reverse=True):
            key = bucket(Timeline.taken_at(backup))
            if key in kept:
                continue
            if len(kept) == limit:
                break
            kept[key] = backup.id
        return set(kept.values())
