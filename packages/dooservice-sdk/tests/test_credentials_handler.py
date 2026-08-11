"""Storing the agent's NATS identity.

A truncated or unreadable credentials file is an agent that cannot reconnect and
cannot be reached to be fixed, so the write is the whole story here.
"""

from __future__ import annotations

from pathlib import Path
import stat
from types import SimpleNamespace
from typing import Any

import msgspec
import pytest

from dooservice_sdk.jobs.handlers.credentials import NatsCredentialsSet


class FakeSdk:
    def __init__(self, path: Path) -> None:
        self.config = SimpleNamespace(nats_creds_path=path)


def context(path: Path, args: dict[str, Any]) -> Any:
    async def progress(stage: str, pct: int) -> None:  # pragma: no cover
        pass

    return SimpleNamespace(args=args, sdk=FakeSdk(path), progress=progress, scheduler=None)


CREDS = "-----BEGIN NATS USER JWT-----\neyJhbGc\n------END NATS USER JWT------\n"


async def test_the_credentials_land_on_disk(tmp_path: Path) -> None:
    path = tmp_path / "nats.creds"

    result = await NatsCredentialsSet().run(context(path, {"creds": CREDS, "expires_at": 99}))

    assert path.read_text() == CREDS
    assert result == {"path": str(path), "expires_at": 99}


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

    with pytest.raises(msgspec.ValidationError):
        await NatsCredentialsSet().run(context(path, {"expires_at": 2}))

    assert path.read_text() == CREDS
    assert not (tmp_path / "nats.creds.new").exists()
