"""The signed document every server converges to."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
import hashlib
from urllib.parse import urlsplit

import msgspec

from .constants import OLD_PLATFORM_NAME, PLATFORM, ROLLOUT_BUCKETS
from .errors import ReleaseSignatureError
from .platform import PlatformImages, Ring


class NoteKind(StrEnum):
    AGENT = "agent"
    IMAGES = "images"


class ReleaseNote(msgspec.Struct, frozen=True):
    """What one agent release or one build of the images brings, written for the customer.

    Taken from the `### Novedades` of its changelog, a line per change and language: `lines`
    is by language code, `es` and `en`. `version` is the agent's release or the images'
    revision, and `platform` the one it first came with, so the panel can show a server what
    is new for it: the agent releases above its own, the builds of platforms it has not had.
    """

    kind: NoteKind
    version: str
    date: str = ""
    platform: str = ""
    lines: dict[str, list[str]] = msgspec.field(default_factory=dict)


class AgentBinary(msgspec.Struct):
    """One build of a release: where it is under the download host, and its hash."""

    path: str
    sha256: str


class ReleaseManifest(msgspec.Struct):
    """The current platform and how far it has gone.

    `min_version` is the oldest agent still allowed to work: below it, a server updates
    at once whatever its settings, and the orchestrator sends it nothing else. `urgent`
    skips the server's maintenance window. `canary` lists the servers the platform has
    reached by name, `early` whether it has reached the servers that asked to go first, and
    `rollout_percent` the share of everybody else. `fleet` is the orchestrator those first two
    rings belong to: a server that answers to another orchestrator, installed on its own, is
    in neither, whatever its name, and takes the platform with everybody else.

    `companions` are the binaries that travel with this agent, by name — `gitd` — and
    `images` what the server's containers run; both are trusted through this document.
    `platform` names the whole of it — `2026.10.3`, the third of that month — and
    `platform_at` says when it was made, kept as it moves from ring to ring; `ring` and
    `ring_since` say where the rollout is and since when, and `halted` that it stopped there
    because a server went wrong. A platform named the old way, `2026.10.09.0737`, has no
    `platform_at`: its name is the moment it was made.
    `notes` are what the latest agent releases and image builds brought, newest first, for
    the panel to show; each manifest carries them over and adds its own.
    Agents older than these fields ignore them and follow `canary` and the share.
    """

    version: str
    binaries: dict[str, AgentBinary]
    companions: dict[str, AgentBinary] = msgspec.field(default_factory=dict)
    min_version: str = ""
    urgent: bool = False
    rollout_percent: int = 0
    canary: list[str] = msgspec.field(default_factory=list)
    published_at: str = ""
    platform: str = ""
    platform_at: str = ""
    images: PlatformImages = msgspec.field(default_factory=PlatformImages)
    ring: Ring = Ring.ALL
    ring_since: str = ""
    early: bool = False
    halted: bool = False
    notes: list[ReleaseNote] = msgspec.field(default_factory=list)
    fleet: str = ""

    def reaches(self, agent_id: str, early_member: bool = False, orchestrator: str = "") -> bool:
        """Whether the rollout has got as far as this server.

        `orchestrator` is the one the server answers to; the orchestrator asking about its
        own servers leaves it empty. Each server has a fixed place from 0 to 99, taken from
        its id, so raising the share only ever adds servers and the same ones go first every
        time.
        """
        named = agent_id in self.canary or (self.early and early_member)
        if named and self.in_fleet(orchestrator):
            return True
        place = int(hashlib.sha256(agent_id.encode()).hexdigest()[:8], 16) % ROLLOUT_BUCKETS
        return place < self.rollout_percent

    def in_fleet(self, orchestrator: str) -> bool:
        """Whether a server answering to `orchestrator` is one of `fleet`'s: the same host,
        whatever the scheme, port or path each was written with."""
        if not self.fleet or not orchestrator:
            return True
        return urlsplit(orchestrator.strip()).hostname == urlsplit(self.fleet.strip()).hostname

    def made_at(self) -> datetime | None:
        """When this platform was made: its `platform_at`, or the moment an old name says."""
        try:
            if self.platform_at:
                return datetime.fromisoformat(self.platform_at)
            return datetime.strptime(self.platform, OLD_PLATFORM_NAME).replace(tzinfo=UTC)
        except ValueError:
            return None

    def binary(self) -> AgentBinary:
        """The build for the platform agents run on."""
        try:
            return self.binaries[PLATFORM]
        except KeyError as missing:
            raise ReleaseSignatureError(f"no {PLATFORM} build in {self.version}") from missing
