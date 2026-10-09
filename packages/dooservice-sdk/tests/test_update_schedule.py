"""A server updates in the hours its owner set, read in its own time zone."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import cast

from dooservice_transport.protocol.update_schedule import UpdateSchedule, UpdateWindow
import msgspec
import pytest

from dooservice_sdk import DooServiceSDK
from dooservice_sdk.errors import UnknownTimezoneError
from dooservice_sdk.jobs.context import JobContext
from dooservice_sdk.jobs.handlers.platform import AgentSettings
from dooservice_sdk.platform.requested import RequestedPlatform
from dooservice_sdk.platform.schedule import ScheduleFile, UpdateClock

LIMA = UpdateSchedule(timezone="America/Lima", maintenance_window=UpdateWindow(2, 5))


async def nothing(stage: str, pct: int) -> None:
    pass


def settings_job(tmp_path: Path, args: dict) -> JobContext:
    sdk = cast("DooServiceSDK", SimpleNamespace(config=SimpleNamespace(data_dir=tmp_path)))
    return JobContext(args=args, sdk=sdk, progress=nothing)


def test_the_window_is_read_in_the_servers_time_zone() -> None:
    clock = UpdateClock(LIMA)
    assert clock.in_maintenance(datetime(2026, 10, 9, 8, 30, tzinfo=UTC))
    assert not clock.in_maintenance(datetime(2026, 10, 9, 19, 30, tzinfo=UTC))


def test_a_window_may_wrap_past_midnight() -> None:
    window = UpdateWindow(22, 2)
    assert window.contains(23)
    assert window.contains(1)
    assert not window.contains(2)
    assert not window.contains(21)


def test_summer_time_moves_the_window_with_the_clock() -> None:
    clock = UpdateClock(UpdateSchedule(timezone="Europe/Berlin", maintenance_window=UpdateWindow(2, 5)))
    assert clock.in_maintenance(datetime(2026, 7, 1, 0, 30, tzinfo=UTC))
    assert clock.in_maintenance(datetime(2026, 1, 15, 1, 30, tzinfo=UTC))
    assert not clock.in_maintenance(datetime(2026, 1, 15, 0, 30, tzinfo=UTC))


def test_an_agent_without_a_window_restarts_at_any_hour() -> None:
    assert UpdateClock(LIMA).agent_may_restart(datetime(2026, 10, 9, 17, 0, tzinfo=UTC))
    own = msgspec.structs.replace(LIMA, agent_window=UpdateWindow(9, 12))
    assert not UpdateClock(own).agent_may_restart(datetime(2026, 10, 9, 22, 0, tzinfo=UTC))
    assert UpdateClock(own).agent_may_restart(datetime(2026, 10, 9, 15, 0, tzinfo=UTC))


def test_without_a_file_the_defaults_hold(tmp_path: Path) -> None:
    assert ScheduleFile(tmp_path).read() == UpdateSchedule()


def test_an_unknown_time_zone_on_disk_leaves_the_defaults(tmp_path: Path) -> None:
    stored = ScheduleFile(tmp_path)
    stored.write(UpdateSchedule(timezone="Mars/Olympus"))
    assert stored.read() == UpdateSchedule()


def test_the_schedule_is_not_read_through_a_link(tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere.json"
    elsewhere.write_bytes(msgspec.json.encode(LIMA))
    stored = ScheduleFile(tmp_path)
    stored.path.parent.mkdir(parents=True)
    stored.path.symlink_to(elsewhere)
    assert stored.read() == UpdateSchedule()


async def test_the_owners_hours_are_kept_when_they_arrive(tmp_path: Path) -> None:
    result = await AgentSettings().run(settings_job(tmp_path, {"schedule": msgspec.to_builtins(LIMA)}))
    assert ScheduleFile(tmp_path).read() == LIMA
    assert result["schedule"]["timezone"] == "America/Lima"


async def test_settings_without_hours_leave_the_ones_there(tmp_path: Path) -> None:
    ScheduleFile(tmp_path).write(LIMA)
    await AgentSettings().run(settings_job(tmp_path, {"early_updates": True}))
    assert ScheduleFile(tmp_path).read() == LIMA


async def test_a_time_zone_this_server_does_not_know_is_refused(tmp_path: Path) -> None:
    with pytest.raises(UnknownTimezoneError):
        await AgentSettings().run(settings_job(tmp_path, {"schedule": {"timezone": "Mars/Olympus"}}))
    assert ScheduleFile(tmp_path).read() == UpdateSchedule()


def test_a_requested_platform_covers_that_one_only(tmp_path: Path) -> None:
    requested = RequestedPlatform(tmp_path)
    assert not requested.covers("2026.10.09.2018")
    requested.set("2026.10.09.2018")
    assert requested.covers("2026.10.09.2018")
    assert not requested.covers("2026.10.12.0300")
    assert not requested.covers("")
