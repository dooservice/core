from __future__ import annotations

import base64
from typing import Any

from dooservice_transport.errors import ReleaseSignatureError
from dooservice_transport.releases import AgentBinary, AgentVersion, ReleaseManifest, ReleaseSignature
import msgspec
import nacl.signing
import pytest


def keypair() -> tuple[str, str]:
    key = nacl.signing.SigningKey.generate()
    return base64.b64encode(bytes(key)).decode(), base64.b64encode(bytes(key.verify_key)).decode()


def manifest(**fields: Any) -> bytes:
    defaults: dict[str, Any] = {
        "version": "1.85.0",
        "binaries": {"linux-amd64": AgentBinary(path="agent/1.85.0/dooservice-agent", sha256="ab" * 32)},
    }
    return msgspec.json.encode(ReleaseManifest(**{**defaults, **fields}))


def test_a_signed_manifest_is_accepted() -> None:
    seed, public = keypair()
    document = manifest(min_version="1.84.0")
    accepted = ReleaseSignature.verify(document, ReleaseSignature.sign(document, seed), (public,))
    assert accepted.version == "1.85.0"
    assert accepted.min_version == "1.84.0"


def test_any_change_after_signing_is_refused() -> None:
    seed, public = keypair()
    signature = ReleaseSignature.sign(manifest(), seed)
    with pytest.raises(ReleaseSignatureError):
        ReleaseSignature.verify(manifest(urgent=True), signature, (public,))


def test_another_key_is_refused() -> None:
    seed, _ = keypair()
    _, other = keypair()
    document = manifest()
    with pytest.raises(ReleaseSignatureError):
        ReleaseSignature.verify(document, ReleaseSignature.sign(document, seed), (other,))


def test_a_retiring_key_still_verifies_beside_the_new_one() -> None:
    seed, public = keypair()
    _, newer = keypair()
    document = manifest()
    assert ReleaseSignature.verify(document, ReleaseSignature.sign(document, seed), (newer, public)).version == "1.85.0"


def test_garbage_signature_is_refused() -> None:
    _, public = keypair()
    with pytest.raises(ReleaseSignatureError):
        ReleaseSignature.verify(manifest(), "not base64!!", (public,))


def test_versions_compare_as_numbers() -> None:
    assert AgentVersion.older("1.99.0", "1.100.0")
    assert not AgentVersion.older("1.100.0", "1.99.0")
    assert not AgentVersion.older("1.84.0", "1.84.0")
    assert not AgentVersion.older("1.0.0", "")
    assert AgentVersion.older("", "1.0.0")


def test_canaries_go_first_and_the_share_only_adds_servers() -> None:
    release = msgspec.json.decode(manifest(canary=["canary-1"]), type=ReleaseManifest)
    assert release.reaches("canary-1")
    assert not release.reaches("customer-1")
    servers = [f"server-{number}" for number in range(400)]
    reached_at = {}
    for percent in (10, 50, 100):
        release.rollout_percent = percent
        reached_at[percent] = {server for server in servers if release.reaches(server)}
    assert reached_at[10] <= reached_at[50] <= reached_at[100]
    assert len(reached_at[100]) == 400
    assert 10 < len(reached_at[10]) < 80


def test_a_server_of_another_orchestrator_waits_for_everybody_whatever_its_name() -> None:
    release = msgspec.json.decode(manifest(canary=["canary-1"]), type=ReleaseManifest)
    release.fleet = "https://api.dooservice.sh"
    release.early = True
    assert release.reaches("canary-1", orchestrator="https://api.dooservice.sh/")
    assert release.reaches("canary-1", orchestrator="HTTPS://API.dooservice.sh:443/api/v2")
    assert not release.reaches("canary-1", orchestrator="https://orchestrator.example.com")
    assert not release.reaches("customer-1", early_member=True, orchestrator="https://orchestrator.example.com")
    release.rollout_percent = 100
    assert release.reaches("canary-1", orchestrator="https://orchestrator.example.com")
