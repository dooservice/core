"""Which agent is current, what else the server runs, and the signature that proves it.

The manifest is what every server checks before replacing its own agent or any image it
runs, and what the orchestrator reads to know the oldest agent it still talks to. What
it names is trusted through its hash or digest, and the manifest only through the
signature: whoever can write to the download host still cannot make a server install
anything the release key did not sign.
"""

from __future__ import annotations

from .constants import MANIFEST_PATH, PLATFORM, RELEASE_PUBLIC_KEYS, SIGNATURE_PATH
from .manifest import AgentBinary, NoteKind, ReleaseManifest, ReleaseNote
from .platform import RING_MINIMUM_HOURS, PinnedImage, PlatformImages, Ring
from .signature import ReleaseSignature
from .versions import AgentVersion

__all__ = [
    "MANIFEST_PATH",
    "PLATFORM",
    "RELEASE_PUBLIC_KEYS",
    "RING_MINIMUM_HOURS",
    "SIGNATURE_PATH",
    "AgentBinary",
    "AgentVersion",
    "NoteKind",
    "PinnedImage",
    "PlatformImages",
    "ReleaseManifest",
    "ReleaseNote",
    "ReleaseSignature",
    "Ring",
]
