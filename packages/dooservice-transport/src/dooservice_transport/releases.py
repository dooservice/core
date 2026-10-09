"""Which agent is current, and the signature that proves the platform said so.

The manifest is what every server checks before replacing its own agent, and what
the orchestrator reads to know the oldest agent it still talks to. The binary it
names is trusted through the manifest's hash, and the manifest only through the
signature: whoever can write to the download host still cannot make a server
install anything the release key did not sign.

The private half of the key signs in the release workflow. The public halves are
here, more than one so that a new key can be added a release before the old one is
retired.
"""

from __future__ import annotations

import base64
import binascii
import hashlib

import msgspec
import nacl.exceptions
import nacl.signing

from .errors import ReleaseSignatureError

RELEASE_PUBLIC_KEYS = ("xpTjMWnD7WWkNeFds6UNqSKnS7Gvifzzp3/znD/ougg=",)
MANIFEST_PATH = "agent/manifest.json"
SIGNATURE_PATH = "agent/manifest.json.sig"
PLATFORM = "linux-amd64"
ROLLOUT_BUCKETS = 100


class AgentBinary(msgspec.Struct):
    """One build of a release: where it is under the download host, and its hash."""

    path: str
    sha256: str


class ReleaseManifest(msgspec.Struct):
    """The current release and how far it has gone.

    `min_version` is the oldest agent still allowed to work: below it, a server updates
    at once whatever its settings, and the orchestrator sends it nothing else. `urgent`
    skips the server's maintenance window. `rollout_percent` is the share of servers
    the release has reached; the `canary` servers get it first, whatever the share.

    `companions` are the binaries that travel with this agent, by name — `gitd` — and
    are trusted the same way: through their hash, in this signed document.
    """

    version: str
    binaries: dict[str, AgentBinary]
    companions: dict[str, AgentBinary] = msgspec.field(default_factory=dict)
    min_version: str = ""
    urgent: bool = False
    rollout_percent: int = 0
    canary: list[str] = msgspec.field(default_factory=list)
    published_at: str = ""

    def reaches(self, agent_id: str) -> bool:
        """Whether the rollout has got as far as this server.

        Each server has a fixed place from 0 to 99, taken from its id, so raising the
        share only ever adds servers and the same ones go first every time.
        """
        if agent_id in self.canary:
            return True
        place = int(hashlib.sha256(agent_id.encode()).hexdigest()[:8], 16) % ROLLOUT_BUCKETS
        return place < self.rollout_percent

    def binary(self) -> AgentBinary:
        """The build for the platform agents run on."""
        try:
            return self.binaries[PLATFORM]
        except KeyError as missing:
            raise ReleaseSignatureError(f"no {PLATFORM} build in {self.version}") from missing


class AgentVersion:
    """Release numbers compared as numbers, so 1.100.0 comes after 1.99.0."""

    @staticmethod
    def key(version: str) -> tuple[int, ...]:
        """The comparable form of a version; anything unreadable sorts first."""
        try:
            return tuple(int(part) for part in version.strip().removeprefix("v").split("."))
        except ValueError:
            return (0,)

    @classmethod
    def older(cls, version: str, than: str) -> bool:
        """Whether `version` comes before `than`. Nothing is older than an empty `than`."""
        return bool(than) and cls.key(version) < cls.key(than)


class ReleaseSignature:
    """Signing a manifest, and accepting one only when a trusted key signed it."""

    @staticmethod
    def sign(document: bytes, seed: str) -> str:
        """The signature of the exact bytes of a manifest, in base64."""
        key = nacl.signing.SigningKey(base64.b64decode(seed.strip()))
        return base64.b64encode(key.sign(document).signature).decode()

    @staticmethod
    def verify(document: bytes, signature: str, keys: tuple[str, ...] = RELEASE_PUBLIC_KEYS) -> ReleaseManifest:
        """The manifest those bytes describe, if one of `keys` signed them."""
        try:
            raw_signature = base64.b64decode(signature.strip(), validate=True)
        except (binascii.Error, ValueError) as unreadable:
            raise ReleaseSignatureError("the signature is not base64") from unreadable
        for key in keys:
            try:
                nacl.signing.VerifyKey(base64.b64decode(key)).verify(document, raw_signature)
            except (nacl.exceptions.BadSignatureError, ValueError):
                continue
            try:
                return msgspec.json.decode(document, type=ReleaseManifest)
            except msgspec.DecodeError as malformed:
                raise ReleaseSignatureError(f"signed, but not a manifest: {malformed}") from malformed
        raise ReleaseSignatureError("no trusted key signed it")
