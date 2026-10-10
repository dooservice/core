"""A pre-deploy backup lives for a time, not until the next deploy.

It undoes a deploy that went wrong. Once people have worked on top of the new code,
restoring it would throw that work away, so it is not kept for when it is no use.
"""

from __future__ import annotations

from .retention_cases import a_pre_deploy, development, production


def test_a_production_pre_deploy_lasts_a_day() -> None:
    recent = a_pre_deploy(hours_ago=20)
    yesterdays = a_pre_deploy(hours_ago=25)

    assert production().survivors([recent, yesterdays]) == {recent.id}


def test_a_development_pre_deploy_lasts_six_hours() -> None:
    recent = a_pre_deploy(hours_ago=5)
    this_mornings = a_pre_deploy(hours_ago=7)

    assert development().survivors([recent, this_mornings]) == {recent.id}


def test_a_quiet_environment_does_not_keep_its_last_pre_deploy_for_ever() -> None:
    """It used to stay until the next deploy: on an environment nobody deploys, for ever."""
    only_one = a_pre_deploy(hours_ago=24 * 30)

    assert production().survivors([only_one]) == set()


def test_no_more_than_three_pre_deploys_even_within_the_day() -> None:
    deploys = [a_pre_deploy(hours_ago=hour) for hour in range(6)]

    assert production().survivors(deploys) == {backup.id for backup in deploys[:3]}


def test_the_pre_deploy_of_a_failed_deploy_stays_three_days() -> None:
    """Somebody has to work out what happened, and that needs the state from before."""
    failed = a_pre_deploy(hours_ago=60)
    older = a_pre_deploy(hours_ago=80)

    kept = production(failed=frozenset({failed.id, older.id})).survivors([failed, older])

    assert kept == {failed.id}
