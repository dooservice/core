"""Reaching NATS encrypted from the internet.

The platform's NATS speaks plain text inside its own network. From the internet it sits
behind a proxy that terminates TLS and picks the backend by the name in the handshake.
NATS normally speaks first, in plain text, so a client opens with TLS instead
(`tls_handshake_first`) for the proxy to see that name at all.

nats-py does not encrypt because an address says `tls://`: it upgrades only when the
server asks, and behind the proxy the server never does. So the handshake is asked for
here, explicitly, for every `tls://` address, against the public certificate authorities
from certifi: a binary built with PyInstaller does not find the system's.

A `nats://` address is left as it is: the orchestrator inside the deployment, and agents
not moved yet.
"""

from __future__ import annotations

import ssl
from typing import Any
from urllib.parse import urlparse

import certifi

from .constants import TLS_SCHEME


class NatsTls:
    """The connect options that make an address encrypted, or none for a plain one."""

    @staticmethod
    def encrypted(url: str) -> bool:
        return urlparse(url).scheme == TLS_SCHEME

    @staticmethod
    def connect_options(url: str) -> dict[str, Any]:
        if not NatsTls.encrypted(url):
            return {}
        return {
            "tls": ssl.create_default_context(cafile=certifi.where()),
            "tls_handshake_first": True,
        }
