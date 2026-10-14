"""The PostgreSQL superuser's password: the one configured, or one made for this server.

Nobody is asked for it and no value is shared between servers. A server whose
configuration names none gets a random one the first time it is needed, kept beside
its data and readable only by the agent, and the same one every time after that.
"""

from __future__ import annotations

import os
from pathlib import Path
import secrets

from .constants import PASSWORD_BYTES


class SuperuserPassword:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "secrets" / "postgres-superuser"

    def resolve(self, configured: str) -> str:
        if configured:
            return configured
        if self.path.exists():
            return self.path.read_text().strip()
        return self.create()

    def create(self) -> str:
        password = secrets.token_hex(PASSWORD_BYTES)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w") as kept:
            kept.write(password)
        return password
