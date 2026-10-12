"""How a console on production reaches its database: reading as a role of its own, and
writing only while changes are allowed.

The session's container is given the read-only role. Allowing changes writes the
environment's own credentials, and until when they count, into the session's control
directory, which the container can read but not write; the agent removes them itself
when the time is up, and drops the read-only role when the session ends.
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
import time

from .read_role import ConsoleReadRole
from .sidecar import OperatorWorkspace

log = logging.getLogger(__name__)

CHANGES_UNTIL_FILE = "changes-until"
WRITE_CREDENTIALS_FILE = "write-credentials"


class ProductionAccess:
    def __init__(self, read_role: ConsoleReadRole, session_id: str, workspace: OperatorWorkspace) -> None:
        self.read_role = read_role
        self.session_id = session_id
        self.database = workspace.database
        self.write_user = workspace.database_user
        self.write_password = workspace.database_password
        self.workspace = workspace
        self.expiry: asyncio.TimerHandle | None = None

    async def open(self) -> None:
        """From here on the session's container knows only the read-only role."""
        role, password = await self.read_role.create(self.session_id, self.database)
        self.workspace.database_user, self.workspace.database_password = role, password

    def allow(self, control_dir: Path, until: float) -> None:
        if self.expiry is not None:
            self.expiry.cancel()
            self.expiry = None
        if until <= time.time():
            self.forbid(control_dir)
            return
        self.write(
            control_dir / WRITE_CREDENTIALS_FILE,
            json.dumps({"user": self.write_user, "password": self.write_password, "until": until}),
            mode=0o600,
        )
        self.write(control_dir / CHANGES_UNTIL_FILE, f"{until:.0f}\n", mode=0o644)
        self.expiry = asyncio.get_running_loop().call_later(until - time.time(), self.forbid, control_dir)

    def forbid(self, control_dir: Path) -> None:
        for name in (WRITE_CREDENTIALS_FILE, CHANGES_UNTIL_FILE):
            (control_dir / name).unlink(missing_ok=True)

    async def close(self, control_dir: Path) -> None:
        if self.expiry is not None:
            self.expiry.cancel()
        self.forbid(control_dir)
        try:
            await self.read_role.drop(self.session_id, self.database)
        except Exception:
            log.exception("Console %s: could not drop its read-only role", self.session_id)

    @staticmethod
    def write(path: Path, text: str, mode: int) -> None:
        """Written whole and moved into place, so nothing reads half of it."""
        partial = path.with_suffix(".partial")
        partial.write_text(text)
        partial.chmod(mode)
        partial.replace(path)
