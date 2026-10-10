"""What an environment keeps when the policy runs.

All of it decided from dates, so all of it testable without a database, a clock or
ninety days of real backups.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from dooservice_models import BackupSource, BackupStatus

from .retention_cases import NOW, a_backup, development, nightly, production


def test_ninety_days_leave_the_three_windows() -> None:
    """7 + 4 + 3 is a ceiling, not a sum: one backup can be the day's, the week's and the
    month's at once, and it is kept once."""
    backups = nightly(90)

    kept = production().survivors(backups)

    assert 7 <= len(kept) <= 14
    assert {backup.id for backup in backups[:7]} <= kept
    oldest_first = sorted((b for b in backups if b.id in kept), key=lambda b: b.created_at, reverse=True)
    assert oldest_first[-1].created_at < backups[30].created_at


def test_two_backups_the_same_day_count_as_one_day() -> None:
    morning = a_backup(NOW.replace(hour=3))
    afternoon = a_backup(NOW.replace(hour=15))

    kept = production().survivors([morning, afternoon, *nightly(6, NOW - timedelta(days=1))])

    assert afternoon.id in kept
    assert morning.id not in kept


def test_a_month_of_dailies_keeps_something_from_each_week() -> None:
    backups = nightly(30)

    kept = production().survivors(backups)
    weeks = {datetime.fromisoformat(b.created_at).isocalendar()[:2] for b in backups if b.id in kept}

    assert len(weeks) >= 4


def test_an_environment_with_three_backups_loses_none() -> None:
    assert production().retirable(nightly(3)) == []


def test_backups_already_retired_or_running_are_left_alone() -> None:
    retired = a_backup(NOW - timedelta(days=40), status=BackupStatus.DROPPED)
    running = a_backup(NOW, status=BackupStatus.IN_PROGRESS)

    going = {backup.id for backup in production().retirable([*nightly(30), retired, running])}

    assert retired.id not in going
    assert running.id not in going


def test_manual_backups_keep_three_in_production_and_two_in_development() -> None:
    manual = [a_backup(NOW - timedelta(days=n), source=BackupSource.MANUAL) for n in range(9)]

    assert production().survivors(manual) == {backup.id for backup in manual[:3]}
    assert development().survivors(manual) == {backup.id for backup in manual[:2]}


def test_production_always_keeps_two_good_backups() -> None:
    """Even when no window keeps anything: two manual backups from a year ago stay if they
    are all the good ones the environment has."""
    old = [a_backup(NOW - timedelta(days=365 + n), source=BackupSource.MANUAL) for n in range(5)]

    kept = production().survivors(old)

    assert len(kept) == 3
    assert development().survivors(old) == {backup.id for backup in old[:2]}


def test_the_floor_does_not_count_pre_deploys() -> None:
    """A pre-deploy backup is the database alone, with no files: it stands in for no full one."""
    old = a_backup(NOW - timedelta(days=400))
    before_deploy = a_backup(NOW - timedelta(hours=1), source=BackupSource.PRE_DEPLOY)

    kept = production().survivors([old, before_deploy])

    assert kept == {old.id, before_deploy.id}
