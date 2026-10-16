"""What the orchestrator sends a server's collector, and what the collector answers.

The orchestrator says what is still wanted on the server; the server adds what its own
database knows, and only what neither knows goes. The answer lists every thing taken away,
for the history of the server in the panel.
"""

from __future__ import annotations

from enum import StrEnum

import msgspec


class LeftoverKind(StrEnum):
    CONTAINER = "container"
    VOLUME = "volume"
    DATABASE = "database"
    ROLE = "role"
    POOLER = "pooler"
    FOLDER = "folder"
    IMAGE = "image"
    CERTIFICATE = "certificate"
    RECORD = "record"
    HOSTNAME = "hostname"


class CollectorTrigger(StrEnum):
    SCHEDULED = "scheduled"
    MANUAL = "manual"


class CollectorWanted(msgspec.Struct):
    """What the orchestrator still holds for this server: its projects, the environments it
    published or keeps as temporary copies, and every name that must keep its certificate."""

    project_ids: list[str] = msgspec.field(default_factory=list)
    project_names: list[str] = msgspec.field(default_factory=list)
    environment_ids: list[str] = msgspec.field(default_factory=list)
    hostnames: list[str] = msgspec.field(default_factory=list)
    now: bool = False


class Removed(msgspec.Struct):
    kind: LeftoverKind
    name: str
    freed_bytes: int = 0


class CollectorReport(msgspec.Struct):
    """`ran` is false when the round was not due, or the server was busy; `halted` says why a
    round stopped before taking anything away. `environment_ids` is what the server holds."""

    ran: bool = False
    halted: str = ""
    removed: list[Removed] = msgspec.field(default_factory=list)
    environment_ids: list[str] = msgspec.field(default_factory=list)

    @property
    def freed_bytes(self) -> int:
        return sum(item.freed_bytes for item in self.removed)
