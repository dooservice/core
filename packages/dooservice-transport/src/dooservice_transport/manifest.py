"""The signed document every server converges to."""

from __future__ import annotations

import hashlib

import msgspec

from .errors import ReleaseSignatureError
from .platform import PlatformImages, Ring

MANIFEST_PATH = "agent/manifest.json"
SIGNATURE_PATH = "agent/manifest.json.sig"
PLATFORM = "linux-amd64"
ROLLOUT_BUCKETS = 100


class AgentBinary(msgspec.Struct):
    """One build of a release: where it is under the download host, and its hash."""

    path: str
    sha256: str


class ReleaseManifest(msgspec.Struct):
    """The current platform and how far it has gone.

    `min_version` is the oldest agent still allowed to work: below it, a server updates
    at once whatever its settings, and the orchestrator sends it nothing else. `urgent`
    skips the server's maintenance window. `canary` lists the servers the platform has
    reached by name, `early` whether it has reached the servers that asked to go first,
    and `rollout_percent` the share of everybody else.

    `companions` are the binaries that travel with this agent, by name — `gitd` — and
    `images` what the server's containers run; both are trusted through this document.
    `platform` names the whole of it, `ring` and `ring_since` say where the rollout is
    and since when, and `halted` that it stopped there because a server went wrong.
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
    images: PlatformImages = msgspec.field(default_factory=PlatformImages)
    ring: Ring = Ring.ALL
    ring_since: str = ""
    early: bool = False
    halted: bool = False

    def reaches(self, agent_id: str, early_member: bool = False) -> bool:
        """Whether the rollout has got as far as this server.

        Each server has a fixed place from 0 to 99, taken from its id, so raising the
        share only ever adds servers and the same ones go first every time.
        """
        if agent_id in self.canary or (self.early and early_member):
            return True
        place = int(hashlib.sha256(agent_id.encode()).hexdigest()[:8], 16) % ROLLOUT_BUCKETS
        return place < self.rollout_percent

    def binary(self) -> AgentBinary:
        """The build for the platform agents run on."""
        try:
            return self.binaries[PLATFORM]
        except KeyError as missing:
            raise ReleaseSignatureError(f"no {PLATFORM} build in {self.version}") from missing
