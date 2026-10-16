"""Production as the reading job answers it: counts, configuration names and origins."""

from __future__ import annotations

import msgspec

from .enums import ConfigOrigin


class UsageBullet(msgspec.Struct):
    """One line of how an area is used: `5.410 orders`, `2 teams`."""

    label: str
    count: int = 0


class ConfigFact(msgspec.Struct):
    """One piece of configuration read from production, with how many records point at it."""

    kind: str
    name: str
    value: str = ""
    origin: str = ConfigOrigin.MODULE
    count: int = 0


class AreaReading(msgspec.Struct):
    area: str
    records: int = 0
    usage: list[UsageBullet] = msgspec.field(default_factory=list)
    config: list[ConfigFact] = msgspec.field(default_factory=list)


class ReadingResult(msgspec.Struct):
    """Production as it really is: per area, what is used and what it stands on; and what
    was made outside a module, Studio told apart from by hand."""

    read_at: str
    odoo_version: str = ""
    commit: str = ""
    areas: list[AreaReading] = msgspec.field(default_factory=list)
    outside: list[ConfigFact] = msgspec.field(default_factory=list)
    unavailable: list[str] = msgspec.field(default_factory=list)
    modules_used: int = 0
    modules_total: int = 0
    users: dict[str, int] = msgspec.field(default_factory=dict)
    changes: dict[str, int] = msgspec.field(default_factory=dict)
    #: Every counted model and how many records it holds, so a process can be checked
    #: against what the company really uses.
    models: dict[str, int] = msgspec.field(default_factory=dict)
    elapsed_seconds: float = 0
