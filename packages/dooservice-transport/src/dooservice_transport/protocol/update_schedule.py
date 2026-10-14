"""When a server may update: the hours its owner set from the panel.

Two windows, because two things restart for very different reasons. The maintenance
window is when the server may cut service: its shared PostgreSQL, PgDog and Traefik are
swapped then, and its Odoo containers recreated on a new image. The agent window is when
the agent itself may restart to update, which cuts nothing; without one it restarts at any
hour, once it is running nothing. Both are read in the server's time zone, the system's
own when none is set, and each may wrap past midnight: start included, end excluded.

These are the defaults a server keeps until the orchestrator tells it otherwise.
"""

from __future__ import annotations

import msgspec

from .constants import DEFAULT_MAINTENANCE_END_HOUR, DEFAULT_MAINTENANCE_START_HOUR


class UpdateWindow(msgspec.Struct, frozen=True):
    start_hour: int
    end_hour: int

    def contains(self, hour: int) -> bool:
        if self.start_hour <= self.end_hour:
            return self.start_hour <= hour < self.end_hour
        return hour >= self.start_hour or hour < self.end_hour


class UpdateSchedule(msgspec.Struct, frozen=True):
    timezone: str = ""
    automatic: bool = True
    maintenance_window: UpdateWindow = UpdateWindow(DEFAULT_MAINTENANCE_START_HOUR, DEFAULT_MAINTENANCE_END_HOUR)
    agent_window: UpdateWindow | None = None
