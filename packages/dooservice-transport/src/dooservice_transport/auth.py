"""How a transport proves who it is to NATS.

Every client carries its own credentials: a user JWT the orchestrator signed, plus
the key that proves it owns it. There is no shared password to fall back on — the
server does not accept one — so a transport without a credentials file cannot
connect, and says so at connect time rather than authenticating as somebody else.
"""

from __future__ import annotations

from typing import Any

from .errors import MissingCredentialsError


class AuthOptions:
    """How a connection proves who it is to NATS."""

    @staticmethod
    def auth_options(creds_path: str) -> dict[str, Any]:
        """Build the authentication kwargs for `nats.connect`."""
        if not creds_path:
            raise MissingCredentialsError()
        return {"user_credentials": creds_path}
