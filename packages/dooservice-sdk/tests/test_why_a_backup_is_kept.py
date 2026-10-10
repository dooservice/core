"""Each backup says which rule keeps it, so the panel can show it next to the backup."""

from __future__ import annotations

from datetime import timedelta

from dooservice_models import BackupSource
from dooservice_sdk.backup.keeping import Keeping

from .retention_cases import NOW, a_backup, a_pre_deploy, nightly, production


def test_the_newest_nightly_is_the_day_the_week_and_the_month() -> None:
    """Wednesday 26 Aug is all three; Sunday 23 Aug closes its week; Tuesday 25 is a day."""
    backups = nightly(40)

    reasons = Keeping.reasons(production(), backups)

    assert reasons[backups[0].id] == ["daily", "weekly", "monthly"]
    assert reasons[backups[3].id] == ["daily", "weekly"]
    assert reasons[backups[1].id] == ["daily"]


def test_a_nightly_out_of_every_window_is_kept_for_nothing() -> None:
    """Wednesday 12 Aug: not in the last seven days, and not the last of its week or month."""
    backups = nightly(40)

    reasons = Keeping.reasons(production(), backups)

    assert reasons[backups[14].id] == []


def test_a_pre_deploy_and_a_manual_backup_say_so() -> None:
    pre_deploy = a_pre_deploy(2)
    manual = a_backup(NOW - timedelta(days=3), BackupSource.MANUAL)

    reasons = Keeping.reasons(production(), [*nightly(7), pre_deploy, manual])

    assert (reasons[pre_deploy.id], reasons[manual.id]) == (["pre_deploy"], ["manual"])
