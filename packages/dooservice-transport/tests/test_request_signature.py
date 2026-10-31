"""A request signed with an agent's own key, and only that key, is believed."""

from __future__ import annotations

import base64
import json
from pathlib import Path

from dooservice_transport.constants import SIGNATURE_HEADER, SIGNED_AT_HEADER
from dooservice_transport.request_signature import RequestSignature
from dooservice_transport.user_key import UserKey

NOW = 1_800_000_000
BODY = b'{"backup_id":"b1"}'
PATH = "/api/v2/agents/backup-storage/downloads"


def signed(key: UserKey, body: bytes = BODY, now: int = NOW) -> dict[str, str]:
    return RequestSignature.headers(key.seed(), "POST", PATH, body, now)


def verifies(key: UserKey, headers: dict[str, str], body: bytes = BODY, now: int = NOW) -> bool:
    return RequestSignature.verifies(
        key.public_key(), "POST", PATH, headers[SIGNED_AT_HEADER], headers[SIGNATURE_HEADER], body, now
    )


def test_the_key_that_signed_verifies(tmp_path: Path) -> None:
    key = UserKey(tmp_path / "nats.seed")
    key.ensure()

    assert verifies(key, signed(key))


def test_another_key_does_not(tmp_path: Path) -> None:
    mine, theirs = UserKey(tmp_path / "a.seed"), UserKey(tmp_path / "b.seed")
    mine.ensure()
    theirs.ensure()

    assert not verifies(mine, signed(theirs))


def test_another_body_or_an_old_moment_does_not(tmp_path: Path) -> None:
    key = UserKey(tmp_path / "nats.seed")
    key.ensure()

    assert not verifies(key, signed(key), body=b'{"backup_id":"b2"}')
    assert not verifies(key, signed(key), now=NOW + 3600)


def test_the_seed_is_made_once_and_kept_private(tmp_path: Path) -> None:
    key = UserKey(tmp_path / "nats.seed")
    first = key.ensure()

    assert key.ensure() == first
    assert (tmp_path / "nats.seed").stat().st_mode & 0o777 == 0o600
    assert key.holds(key.creds_for(f"e30.{_claims(first)}.sig"))


def _claims(subject: str) -> str:
    return base64.urlsafe_b64encode(json.dumps({"sub": subject}).encode()).decode().rstrip("=")
