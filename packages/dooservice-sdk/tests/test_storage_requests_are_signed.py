"""Every request about a backup is signed with the seed of the key the agent's JWT names."""

from __future__ import annotations

from pathlib import Path

from dooservice_transport.constants import SIGNATURE_HEADER, SIGNED_AT_HEADER
from dooservice_transport.request_signature import RequestSignature
from dooservice_transport.user_key import UserKey

from dooservice_sdk.backup.orchestrated import OrchestratorStorage


def test_a_request_carries_a_signature_by_the_agents_own_key(tmp_path: Path) -> None:
    key = UserKey(tmp_path / "nats.seed")
    public_key = key.ensure()
    creds = tmp_path / "nats.creds"
    creds.write_text(key.creds_for("e30.e30.sig"))
    storage = OrchestratorStorage("https://api.dooservice.test", creds)

    headers = storage.signature("https://api.dooservice.test/api/v2/agents/backup-storage/downloads", b"{}")

    assert RequestSignature.verifies(
        public_key,
        "POST",
        "/api/v2/agents/backup-storage/downloads",
        headers[SIGNED_AT_HEADER],
        headers[SIGNATURE_HEADER],
        b"{}",
        int(headers[SIGNED_AT_HEADER]),
    )
