"""The platform half of the manifest, read by agents old and new."""

from __future__ import annotations

from dooservice_transport.releases import (
    AgentBinary,
    NoteKind,
    PinnedImage,
    PlatformImages,
    ReleaseManifest,
    ReleaseNote,
    Ring,
)
import msgspec

BINARIES = {"linux-amd64": AgentBinary(path="agent/1.88.0/dooservice-agent", sha256="ab" * 32)}


def test_a_manifest_from_before_platforms_reads_as_everybody() -> None:
    document = b'{"version": "1.87.2", "binaries": {}, "rollout_percent": 100}'
    manifest = msgspec.json.decode(document, type=ReleaseManifest)
    assert manifest.ring is Ring.ALL
    assert manifest.images.empty
    assert manifest.reaches("anybody")


def test_an_old_agent_ignores_what_it_does_not_know() -> None:
    class OldManifest(msgspec.Struct):
        version: str
        canary: list[str] = msgspec.field(default_factory=list)
        rollout_percent: int = 0

    manifest = ReleaseManifest(version="1.88.0", binaries=BINARIES, platform="2026.10.09.1200", canary=["agent-1"])
    old = msgspec.json.decode(msgspec.json.encode(manifest), type=OldManifest)
    assert old.canary == ["agent-1"]


def test_the_internal_servers_are_named_before_the_ring_reaches_them() -> None:
    manifest = ReleaseManifest(version="1.88.0", binaries=BINARIES, ring=Ring.INTERNAL, internal_servers=["agent-1"])
    decoded = msgspec.json.decode(msgspec.json.encode(manifest), type=ReleaseManifest)
    assert decoded.internal_servers == ["agent-1"]
    assert not decoded.reaches("agent-1")


def test_early_servers_get_it_only_once_the_ring_says_so() -> None:
    manifest = ReleaseManifest(version="1.88.0", binaries=BINARIES, ring=Ring.CANARY)
    assert not manifest.reaches("customer", early_member=True)
    manifest.early = True
    assert manifest.reaches("customer", early_member=True)
    assert not manifest.reaches("customer", early_member=False)


def test_rings_go_in_order_and_stop_at_everybody() -> None:
    assert Ring.INTERNAL.next() is Ring.CANARY
    assert Ring.EARLY.next() is Ring.ALL
    assert Ring.ALL.next() is Ring.ALL
    assert Ring.EARLY.includes(Ring.CANARY)
    assert not Ring.CANARY.includes(Ring.EARLY)


def test_an_image_is_created_from_its_digest_not_its_tag() -> None:
    image = PinnedImage(repository="ghcr.io/dooservice/dooservice-odoo", tag="18.0", digest="sha256:" + "c" * 64)
    assert image.reference == "ghcr.io/dooservice/dooservice-odoo@sha256:" + "c" * 64
    assert image.label == "ghcr.io/dooservice/dooservice-odoo:18.0"
    assert not PlatformImages(odoo={"18.0": image}).empty


def test_a_manifest_carries_the_notes_of_its_releases() -> None:
    note = {"kind": "agent", "version": "1.97.0", "platform": "2026.10.09.2000", "lines": {"es": ["Horarios"]}}
    signed = {"version": "1.97.0", "binaries": {}, "notes": [note]}
    manifest = msgspec.json.decode(msgspec.json.encode(signed), type=ReleaseManifest)
    expected = ReleaseNote(
        kind=NoteKind.AGENT, version="1.97.0", platform="2026.10.09.2000", lines={"es": ["Horarios"]}
    )
    assert manifest.notes == [expected]


def test_each_ring_keeps_a_platform_its_hours() -> None:
    assert [ring.minimum_hours for ring in Ring] == [2, 24, 48, 0]
