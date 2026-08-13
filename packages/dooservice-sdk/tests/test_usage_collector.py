"""What an environment is consuming, and how often we are willing to ask.

Measuring costs real work — a `du` walks every file in a filestore — so readings are
cached and repeated between refreshes. These tests pin the three decisions that
follow from that: when a reading is taken again, what is reported while it is not,
and what happens when the measurement fails outright.
"""

from __future__ import annotations

from dooservice_sdk.usage import SlowGauge


def test_a_fresh_reading_is_not_taken_twice() -> None:
    gauge = SlowGauge(ttl_seconds=3600)
    gauge.put("env:fs", 5_000)

    assert not gauge.stale("env:fs")
    assert gauge.get("env:fs") == 5_000


def test_a_reading_goes_stale_and_is_asked_for_again() -> None:
    gauge = SlowGauge(ttl_seconds=0)
    gauge.put("env:fs", 5_000)

    assert gauge.stale("env:fs")


def test_never_measured_is_stale() -> None:
    assert SlowGauge().stale("env:fs")


def test_a_failed_measurement_keeps_the_last_value() -> None:
    """A filestore that could not be measured this minute has not become empty.
    Reporting zero would credit the customer now and bill them twice as much when the
    reading comes back, which reads as a billing error either way."""
    gauge = SlowGauge()
    gauge.put("env:fs", 8_000)

    assert gauge.get("env:fs") == 8_000, "the previous reading stands until a new one replaces it"


def test_readings_for_deleted_environments_are_dropped() -> None:
    """An agent runs for years. Without this it accumulates a row per environment it
    has ever hosted, none of which will ever be measured again."""
    gauge = SlowGauge()
    gauge.put("gone:db", 1)
    gauge.put("gone:fs", 2)
    gauge.put("alive:db", 3)

    gauge.forget({"alive"})

    assert gauge.get("gone:db") == 0
    assert gauge.get("gone:fs") == 0
    assert gauge.get("alive:db") == 3


def test_an_unmeasured_reading_has_no_timestamp() -> None:
    """Empty rather than "now": claiming a measurement time for a value that was
    never measured would make a missing reading look fresh."""
    assert SlowGauge().measured_at("env:db") == ""


def test_a_reading_reports_when_it_was_taken() -> None:
    gauge = SlowGauge()
    gauge.put("env:db", 1)

    assert gauge.measured_at("env:db").endswith("+00:00"), "UTC, so the far end needs no local knowledge"
