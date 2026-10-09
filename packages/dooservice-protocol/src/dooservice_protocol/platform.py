"""Arguments of the jobs that keep a server on the published platform."""

from __future__ import annotations

import msgspec


class AgentSettingsArgs(msgspec.Struct):
    """What the owner set for this server. `schedule` is a
    `dooservice_transport.protocol.update_schedule.UpdateSchedule` as plain data, which the
    agent checks as it takes it; none leaves the hours the server has."""

    early_updates: bool = False
    schedule: dict | None = None


class EnvRenewImageArgs(msgspec.Struct):
    environment_id: str
