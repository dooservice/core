"""A credential the orchestrator sends to one agent and nobody else can read.

NATS is encrypted in transit, but in transit is not end to end: the broker sees the
message, so does a capture of that traffic, and so does whoever restores a backup of the
orchestrator's database. Sealing closes all three at once — the token is unreadable to
everything except the agent that published the key it was sealed with.
"""

from __future__ import annotations

import base64
from pathlib import Path

import nacl.exceptions
import nacl.public
import pytest

from dooservice_sdk.sealing import Sealing

TOKEN = "gho_a_real_looking_token"  # noqa: S105


def sealed_for(public_key: str, secret: str) -> str:
    """What the orchestrator does: seal with the public half the agent published."""
    box = nacl.public.SealedBox(nacl.public.PublicKey(base64.b64decode(public_key)))
    return base64.b64encode(box.encrypt(secret.encode())).decode()


def test_what_was_sealed_for_this_agent_opens_here(tmp_path: Path) -> None:
    sealing = Sealing(tmp_path)

    assert sealing.open(sealed_for(sealing.public(), TOKEN)) == TOKEN


def test_the_private_half_stays_on_this_disk_and_is_readable_by_nobody_else(tmp_path: Path) -> None:
    sealing = Sealing(tmp_path)
    sealing.public()

    key = tmp_path / "sealing_key"
    assert key.exists()
    assert oct(key.stat().st_mode)[-3:] == "600"


def test_the_key_is_made_once_and_reused(tmp_path: Path) -> None:
    """An agent that made a new key on every heartbeat would leave the orchestrator
    sealing for a key that no longer opens anything."""
    first = Sealing(tmp_path).public()

    assert Sealing(tmp_path).public() == first


def test_another_agent_cannot_open_it(tmp_path: Path) -> None:
    """The whole point: one agent's credential is not another agent's to read."""
    mine = Sealing(tmp_path / "mine")
    theirs = Sealing(tmp_path / "theirs")

    sealed = sealed_for(mine.public(), TOKEN)

    with pytest.raises(nacl.exceptions.CryptoError):
        theirs.open(sealed)


def test_a_job_that_carries_no_credential_is_the_normal_case(tmp_path: Path) -> None:
    assert Sealing(tmp_path).open("") == ""
