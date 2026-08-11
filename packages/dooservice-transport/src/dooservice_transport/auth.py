"""How a transport proves who it is to NATS.

Two mechanisms coexist while the server migrates from config-mode authorization
to operator mode:

  * the shared user/password of the config-mode server, and
  * a per-identity credentials file (user JWT + nkey seed) issued by the
    orchestrator, which operator mode validates by signature.

A credentials file always wins. A transport handed one never falls back to a
password, so a half-configured deployment fails loudly at connect time instead
of silently authenticating as the shared user.
"""

from __future__ import annotations

from typing import Any


def auth_options(user: str = "", password: str = "", creds_path: str = "") -> dict[str, Any]:
    """Build the authentication kwargs for `nats.connect`."""
    if creds_path:
        return {"user_credentials": creds_path}
    return {"user": user or None, "password": password or None}
