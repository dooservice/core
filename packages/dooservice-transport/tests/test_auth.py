"""Connecting means carrying your own identity."""

from __future__ import annotations

from dooservice_transport.auth import auth_options
from dooservice_transport.errors import MissingCredentialsError
from dooservice_transport.subjects import agent_inbox_prefix
import pytest


def test_a_credentials_file_is_what_connects() -> None:
    assert auth_options("/var/lib/dooservice/nats.creds") == {
        "user_credentials": "/var/lib/dooservice/nats.creds",
    }


def test_connecting_without_credentials_is_refused_here() -> None:
    """There is no shared password behind this any more. Better to say so than to
    hand nats-py nothing and read the failure as a network problem."""
    with pytest.raises(MissingCredentialsError):
        auth_options("")


def test_the_credentials_path_is_actually_importable() -> None:
    """nats-py imports nkeys lazily, so a missing dependency only surfaces at
    connect time — and in a frozen binary, on a server, with no way to install it."""
    import nkeys

    assert hasattr(nkeys, "from_seed")


def test_the_inbox_prefix_is_derived_in_one_place() -> None:
    """Both sides read it from here: the agent connects with it, the orchestrator
    writes it into the agent's JWT. A disagreement is an agent that hangs."""
    assert agent_inbox_prefix("agent-7") == "_INBOX_agent_agent-7"


def test_every_transport_calls_auth_the_way_it_is_declared() -> None:
    """Both transports connect through `auth_options`, and a mismatch here does not
    fail until an agent is running on somebody's server: nothing imports its way into
    `connect()`, so a wrong call site type-checks, lints, and ships.

    It shipped once. The agent crash-looped on every start with "auth_options() takes
    1 positional argument but 3 were given", and the only place that was visible was
    journalctl on the machine.
    """
    import ast
    import inspect
    from pathlib import Path

    from dooservice_transport import agent, orchestrator

    expected = len(inspect.signature(auth_options).parameters)

    for module in (agent, orchestrator):
        tree = ast.parse(Path(module.__file__).read_text())
        calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "auth_options"
        ]
        assert calls, f"{module.__name__} no longer authenticates through auth_options"
        for call in calls:
            given = len(call.args) + len(call.keywords)
            assert given == expected, (
                f"{module.__name__} calls auth_options with {given} arguments, "
                f"but it takes {expected}"
            )
