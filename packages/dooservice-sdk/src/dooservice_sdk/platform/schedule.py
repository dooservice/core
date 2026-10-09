"""The hours this server updates by, kept where both halves of an update read them.

Written by the agent when the orchestrator sends them, read by the agent's platform round
and by the root updater. Trusting the file costs little: all it decides is when a signed
release or platform is taken, never what. It is read without following links and only so
far, and anything wrong with it — missing, unreadable, a time zone nobody knows — leaves
the defaults, which are what a server ran before it had any.
"""

from __future__ import annotations

from datetime import datetime
import logging
import os
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dooservice_transport.protocol.update_schedule import UpdateSchedule
import msgspec

log = logging.getLogger(__name__)

SCHEDULE_FILE = "update/schedule.json"
SCHEDULE_MAX_BYTES = 4096


class ScheduleFile:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / SCHEDULE_FILE

    def read(self) -> UpdateSchedule:
        try:
            descriptor = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)
        except OSError:
            return UpdateSchedule()
        with os.fdopen(descriptor, "rb") as stored:
            content = stored.read(SCHEDULE_MAX_BYTES)
        try:
            schedule = msgspec.json.decode(content, type=UpdateSchedule)
        except msgspec.DecodeError:
            log.warning("The update hours in %s cannot be read; using the defaults", self.path)
            return UpdateSchedule()
        return schedule if UpdateClock.known(schedule.timezone) else UpdateSchedule()

    def write(self, schedule: UpdateSchedule) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        staged = self.path.with_suffix(".tmp")
        staged.write_bytes(msgspec.json.encode(schedule))
        os.replace(staged, self.path)


class UpdateClock:
    """The hour as the schedule reads it: in its time zone, or the system's."""

    def __init__(self, schedule: UpdateSchedule) -> None:
        self.schedule = schedule

    @staticmethod
    def known(timezone: str) -> bool:
        if not timezone:
            return True
        try:
            ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError):
            return False
        return True

    def hour(self, now: datetime | None = None) -> int:
        moment = now or datetime.now().astimezone()
        if self.schedule.timezone:
            moment = moment.astimezone(ZoneInfo(self.schedule.timezone))
        return moment.hour

    def in_maintenance(self, now: datetime | None = None) -> bool:
        return self.schedule.maintenance_window.contains(self.hour(now))

    def agent_may_restart(self, now: datetime | None = None) -> bool:
        """Whether the agent may restart now to update: any hour without a window of its own."""
        window = self.schedule.agent_window
        return window is None or window.contains(self.hour(now))

    @staticmethod
    def system_timezone() -> str:
        """The IANA name of the system's time zone, or nothing when it cannot be told."""
        try:
            target = os.readlink("/etc/localtime")
        except OSError:
            return os.environ.get("TZ", "")
        marker = "zoneinfo/"
        return target.split(marker, 1)[1] if marker in target else ""
