"""A backup far smaller than the one before it fills no slot.

The case that cost a company its data: the database was emptied by mistake, every
night dumped the empty one, and the windows filled with them while the last good
backup was let go.
"""

from __future__ import annotations

from datetime import timedelta

from dooservice_models import BackupType
from dooservice_sdk.backup.suspicion import Suspicion

from .retention_cases import HUNDRED_MB, NOW, a_backup, nightly, production

EMPTY = 3 * 1024 * 1024


def test_an_emptied_database_does_not_push_out_the_good_backups() -> None:
    good = nightly(10, NOW - timedelta(days=2))
    empty = nightly(2, NOW, size=EMPTY)

    kept = production().survivors([*empty, *good])

    assert {backup.id for backup in empty} <= kept, "kept for a week so somebody can look at them"
    assert {backup.id for backup in good[:7]} <= kept


def test_a_suspicious_backup_goes_after_a_week() -> None:
    good = a_backup(NOW - timedelta(days=9))
    empty = a_backup(NOW - timedelta(days=8), size=EMPTY)

    kept = production().survivors([good, empty])

    assert empty.id not in kept
    assert good.id in kept


def test_three_in_a_row_of_the_new_size_are_the_new_normal() -> None:
    """A database that really shrank does not stay suspicious for ever."""
    good = a_backup(NOW - timedelta(days=4))
    smaller = [a_backup(NOW - timedelta(days=n), size=EMPTY) for n in (3, 2, 1)]

    assert Suspicion.among([good, *smaller]) == set()
    assert Suspicion.among([good, *smaller[:2]]) == {smaller[0].id, smaller[1].id}


def test_kinds_are_compared_with_their_own() -> None:
    """A pre-deploy backup is the database alone: smaller than a full one, and not odd for it."""
    full = a_backup(NOW - timedelta(days=1), size=HUNDRED_MB * 20)
    database_only = a_backup(NOW, size=HUNDRED_MB, kind=BackupType.DATABASE)

    assert Suspicion.among([full, database_only]) == set()


def test_tiny_environments_are_not_judged() -> None:
    """From 900 KB to 50 KB says nothing: a new environment moves like that."""
    small = a_backup(NOW - timedelta(days=1), size=900 * 1024)
    smaller = a_backup(NOW, size=50 * 1024)

    assert Suspicion.among([small, smaller]) == set()
