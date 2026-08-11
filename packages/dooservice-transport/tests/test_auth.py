"""A transport must never silently fall back to the shared password."""

from __future__ import annotations

from dooservice_transport.auth import auth_options


def test_password_is_used_when_there_are_no_credentials() -> None:
    assert auth_options(user="agent", password="secret") == {
        "user": "agent",
        "password": "secret",
    }


def test_empty_password_becomes_none_so_nats_py_skips_it() -> None:
    assert auth_options() == {"user": None, "password": None}


def test_credentials_win_over_a_password() -> None:
    """A half-migrated config must fail loudly, not authenticate as the shared user."""
    options = auth_options(user="agent", password="secret", creds_path="/var/lib/x.creds")
    assert options == {"user_credentials": "/var/lib/x.creds"}
    assert "password" not in options
