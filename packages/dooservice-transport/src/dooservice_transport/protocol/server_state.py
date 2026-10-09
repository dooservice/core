"""How a server is doing beyond its health: gitd, and the platform it is converging to."""

from __future__ import annotations

from enum import StrEnum

import msgspec

from .update_schedule import UpdateSchedule


class GitdState(msgspec.Struct):
    """How this server's gitd is doing, as the agent sees it on each heartbeat.

    `installed` is whether the updater put its binary in place; `version` is what it
    answers with, and empty when it does not answer — the server then does its git
    itself, which works and is worth knowing. `pools_bytes` is the disk its pools take.
    """

    installed:   bool = False
    version:     str  = ""
    pools_bytes: int  = 0


class ConvergenceState(StrEnum):
    UP_TO_DATE = "up_to_date"
    NOT_REACHED = "not_reached"
    DOWNLOADING = "downloading"
    WAITING_WINDOW = "waiting_window"
    WAITING_AGENT = "waiting_agent"
    APPLYING = "applying"
    BLOCKED = "blocked"
    FAILED = "failed"


class ComponentState(msgspec.Struct):
    """One piece of the server: what it runs — a version, or an image — whether that is
    what the platform pins, and whether it answered after it last changed. `revision` is
    the tag its container was made from and `pinned` the one the platform wants, both as a
    person reads them: `16-20261010`, `v3.7.14`."""

    running: str = ""
    current: bool = True
    healthy: bool = True
    revision: str = ""
    pinned: str = ""


class PlatformState(msgspec.Struct):
    """Where this server is on its way to the published platform.

    `applied` is the last platform it got all the way to and `target` the one it is
    going to. `failed_step` names what went wrong and was put back, `blocked_by` what
    is keeping it from starting — not enough disk, say. The environments are by id: those
    whose container runs something other than the pinned Odoo image, and of those, the ones
    that did not come up on it. `early` is whether its owner asked for new platforms
    first, as this server last heard it.

    `adopted` is the platform whose images everything new is made from, which comes before
    `applied`: the shared containers and the environments take them later. The revisions are
    tags: what each environment runs, by id, and what the platform pins for each Odoo version.

    `schedule` is the hours this server updates by, as it applies them, and `system_timezone`
    the time zone its system runs on, which the schedule falls back to.
    """

    applied: str = ""
    target: str = ""
    state: ConvergenceState = ConvergenceState.UP_TO_DATE
    failed_step: str = ""
    blocked_by: str = ""
    components: dict[str, ComponentState] = msgspec.field(default_factory=dict)
    environments_pending_image: list[str] = msgspec.field(default_factory=list)
    environments_rejecting_image: list[str] = msgspec.field(default_factory=list)
    early: bool = False
    adopted: str = ""
    environment_revisions: dict[str, str] = msgspec.field(default_factory=dict)
    odoo_revisions: dict[str, str] = msgspec.field(default_factory=dict)
    schedule: UpdateSchedule = msgspec.field(default_factory=UpdateSchedule)
    system_timezone: str = ""
