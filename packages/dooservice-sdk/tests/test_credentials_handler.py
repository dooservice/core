"""Storing the agent's NATS identity.

A truncated or unreadable credentials file is an agent that cannot reconnect and
cannot be reached to be fixed, so the write is the whole story here.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
import stat
from types import SimpleNamespace
from typing import Any

from dooservice_transport.user_key import UserKey
import pytest

from dooservice_sdk.errors import CredentialsNotForThisKeyError, NoCredentialsSentError
from dooservice_sdk.jobs.handlers.credentials import NatsCredentialsSet


class FakeSdk:
    def __init__(self, path: Path) -> None:
        self.config = SimpleNamespace(
            nats_creds_path=path,
            nats_seed_path=path.with_name("nats.seed"),
            nats_url_path=path.with_name("nats.url"),
        )


def context(path: Path, args: dict[str, Any]) -> Any:
    async def progress(stage: str, pct: int) -> None:  # pragma: no cover
        pass

    return SimpleNamespace(args=args, sdk=FakeSdk(path), progress=progress, scheduler=None)


CREDS = "-----BEGIN NATS USER JWT-----\neyJhbGc\n------END NATS USER JWT------\n"


async def test_the_credentials_land_on_disk(tmp_path: Path) -> None:
    path = tmp_path / "nats.creds"

    result = await NatsCredentialsSet().run(context(path, {"creds": CREDS, "expires_at": 99}))

    assert path.read_text() == CREDS
    assert result == {"path": str(path), "expires_at": 99, "nats_url_changed": False}


async def test_the_file_is_never_readable_by_anyone_else(tmp_path: Path) -> None:
    path = tmp_path / "nats.creds"

    await NatsCredentialsSet().run(context(path, {"creds": CREDS, "expires_at": 99}))

    assert stat.S_IMODE(path.stat().st_mode) == 0o600


async def test_the_data_directory_is_created_if_missing(tmp_path: Path) -> None:
    path = tmp_path / "not" / "there" / "nats.creds"

    await NatsCredentialsSet().run(context(path, {"creds": CREDS, "expires_at": 1}))

    assert path.exists()


async def test_a_renewal_replaces_the_previous_identity(tmp_path: Path) -> None:
    path = tmp_path / "nats.creds"
    await NatsCredentialsSet().run(context(path, {"creds": "old", "expires_at": 1}))

    await NatsCredentialsSet().run(context(path, {"creds": CREDS, "expires_at": 2}))

    assert path.read_text() == CREDS


async def test_a_failed_write_leaves_the_working_identity_alone(tmp_path: Path) -> None:
    """Half a credentials file is worse than an expiring one."""
    path = tmp_path / "nats.creds"
    await NatsCredentialsSet().run(context(path, {"creds": CREDS, "expires_at": 1}))

    with pytest.raises(NoCredentialsSentError):
        await NatsCredentialsSet().run(context(path, {"expires_at": 2}))

    assert path.read_text() == CREDS
    assert not (tmp_path / "nats.creds.new").exists()


class JwtFor:
    """An unsigned JWT naming a key: the handler only reads which key it is for."""

    @staticmethod
    def key(public_key: str) -> str:
        body = base64.urlsafe_b64encode(json.dumps({"sub": public_key}).encode()).decode().rstrip("=")
        return f"e30.{body}.sig"


async def test_a_jwt_for_its_own_key_is_put_together_with_the_seed_kept_here(tmp_path: Path) -> None:
    path = tmp_path / "nats.creds"
    key = UserKey(tmp_path / "nats.seed")
    public_key = key.ensure()

    await NatsCredentialsSet().run(context(path, {"jwt": JwtFor.key(public_key), "expires_at": 9}))

    assert key.holds(path.read_text())
    assert key.seed() in path.read_text()


async def test_a_jwt_for_another_key_is_refused_and_the_current_identity_kept(tmp_path: Path) -> None:
    path = tmp_path / "nats.creds"
    await NatsCredentialsSet().run(context(path, {"creds": CREDS, "expires_at": 1}))
    UserKey(tmp_path / "nats.seed").ensure()
    stranger = UserKey(tmp_path / "other.seed").ensure()

    with pytest.raises(CredentialsNotForThisKeyError):
        await NatsCredentialsSet().run(context(path, {"jwt": JwtFor.key(stranger), "expires_at": 9}))

    assert path.read_text() == CREDS


async def test_a_new_address_is_kept_for_the_next_connection(tmp_path: Path) -> None:
    path = tmp_path / "nats.creds"
    url = "tls://nats.dooservice.sh:4443"

    result = await NatsCredentialsSet().run(context(path, {"creds": CREDS, "expires_at": 1, "nats_url": url}))

    assert result["nats_url_changed"] is True
    assert (tmp_path / "nats.url").read_text().strip() == url
