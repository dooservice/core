"""Arguments of the jobs that keep a server on the published platform."""

from __future__ import annotations

import msgspec


class AgentSettingsArgs(msgspec.Struct):
    early_updates: bool = False


class EnvRenewImageArgs(msgspec.Struct):
    environment_id: str
