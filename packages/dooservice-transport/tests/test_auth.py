"""Connecting means carrying your own identity."""

from __future__ import annotations

import base64
import json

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


def test_possession_is_proved_with_the_seed_and_not_the_jwt() -> None:
    """The JWT travels in every connection; only the seed's holder can sign the moment."""
    from dooservice_transport import credentials
    import nkeys

    user = nkeys.from_seed(b"SUAMLK2ZNL35WSMW37E7UD4VZ7ELPKW7DHC3BWBSD2GCZ7IUQQXZIORRBU")
    header = base64.urlsafe_b64encode(b'{"alg":"ed25519-nkey"}').decode().rstrip("=")
    body = base64.urlsafe_b64encode(
        json.dumps({"sub": user.public_key.decode(), "name": "agent-vps-1"}).encode()
    ).decode().rstrip("=")
    jwt = f"{header}.{body}.signature"
    document = credentials.render(jwt, user.seed.decode())

    proof = credentials.prove_possession(document, 1790000000)

    assert proof is not None
    nonce, signature = proof
    assert credentials.possession_holds(jwt, nonce, signature)
    assert not credentials.possession_holds(jwt, "1790000001", signature)
    assert credentials.prove_possession(jwt, 1790000000) is None, "a bare JWT carries no seed"
