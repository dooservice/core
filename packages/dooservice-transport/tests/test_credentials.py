"""The `.creds` format, pinned in one place.

The orchestrator writes these and the agent reads them, from separate releases.
What is asserted here is the agreement between them.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
import stat

from dooservice_transport.credentials import expires_at, read_jwt, render, write

JWT = "aGVhZGVy.eyJleHAiOjE3ODY0OTAzNTR9.c2ln"
SEED = "SUAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"


def test_a_rendered_document_reads_back():
    assert read_jwt(render(JWT, SEED)) == JWT


def test_the_seed_is_in_the_document_but_is_not_the_jwt():
    """Both halves are stored; only one identifies, and only one is ever sent."""
    document = render(JWT, SEED)

    assert SEED in document
    assert read_jwt(document) == JWT


def test_a_bare_jwt_is_accepted_as_itself():
    """So an agent can ask for a replacement without shipping its seed."""
    assert read_jwt(JWT) == JWT
    assert read_jwt(f"  {JWT}\n") == JWT


def test_a_document_without_a_jwt_reads_as_nothing():
    assert read_jwt(f"-----BEGIN USER NKEY SEED-----\n{SEED}\n") is None
    assert read_jwt("") is None


def test_the_expiry_is_read_without_verifying_anything():
    """Planning when to renew does not need the signature checked; only the server
    can do that, and it does."""
    assert expires_at(JWT) == 1786490354


def test_an_unreadable_expiry_is_no_expiry():
    for garbage in ("", "nonsense", "a.!!.c", "a.e30.c"):
        assert expires_at(garbage) is None


def test_storing_it_leaves_it_private(tmp_path: Path):
    path = tmp_path / "nats.creds"

    write(path, render(JWT, SEED))

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert read_jwt(path.read_text()) == JWT


def test_storing_it_creates_the_directory(tmp_path: Path):
    path = tmp_path / "not" / "there" / "nats.creds"

    write(path, "x")

    assert path.exists()


def test_a_replacement_leaves_no_staging_file_behind(tmp_path: Path):
    path = tmp_path / "nats.creds"
    write(path, "first")

    write(path, "second")

    assert path.read_text() == "second"
    assert not (tmp_path / "nats.creds.new").exists()


def test_the_expiry_survives_a_round_trip(tmp_path: Path):
    """The whole point of the pair: what one side writes, the other can act on."""
    claims = base64.urlsafe_b64encode(json.dumps({"exp": 42}).encode()).decode().rstrip("=")
    path = tmp_path / "nats.creds"

    write(path, render(f"h.{claims}.s", SEED))

    stored = read_jwt(path.read_text())
    assert stored is not None
    assert expires_at(stored) == 42
