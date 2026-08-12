"""A transport must never silently fall back to the shared password."""

from __future__ import annotations

from dooservice_transport.auth import auth_options
from dooservice_transport.subjects import agent_inbox_prefix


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


def test_the_inbox_prefix_is_derived_in_one_place() -> None:
    """Both sides read it from here: the agent connects with it, the orchestrator
    writes it into the agent's JWT. A disagreement is an agent that hangs."""
    assert agent_inbox_prefix("agent-7") == "_INBOX_agent_agent-7"


def test_the_credentials_path_is_actually_importable() -> None:
    """nats-py imports nkeys lazily, so a missing dependency only surfaces at
    connect time — and in a frozen binary, on a server, with no way to install it.
    This package enables that path, so it must carry the dependency."""
    import nkeys

    assert hasattr(nkeys, "from_seed")
