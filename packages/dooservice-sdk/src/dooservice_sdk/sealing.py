"""The key that lets the orchestrator send this server a secret only it can open.

A credential that reaches an agent travels over NATS, which is already encrypted in
transit — but in transit is not the same as end to end. The token the orchestrator holds
is sealed for one agent with its own public key, so it is unreadable to the broker, to a
capture of that traffic and to whoever restores a backup of the orchestrator's database.

The private half is made here on first use, kept `0600` beside the agent's other state,
and never leaves the machine. The public half rides along with every heartbeat.
"""

from __future__ import annotations

import base64
from pathlib import Path

import nacl.public


class Sealing:
    def __init__(self, directory: Path) -> None:
        self.private_key = directory / "sealing_key"

    def secret(self) -> nacl.public.PrivateKey:
        if not self.private_key.exists():
            self.private_key.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            made = nacl.public.PrivateKey.generate()
            self.private_key.write_bytes(bytes(made))
            self.private_key.chmod(0o600)
            return made
        return nacl.public.PrivateKey(self.private_key.read_bytes())

    def public(self) -> str:
        """What the orchestrator seals with, as text a heartbeat can carry."""
        return base64.b64encode(bytes(self.secret().public_key)).decode()

    def open(self, sealed: str) -> str:
        """The secret back in the clear, in memory and nowhere else.

        An empty value stays empty: a job that carries no credential is the normal case,
        not an error.
        """
        if not sealed:
            return ""
        return nacl.public.SealedBox(self.secret()).decrypt(base64.b64decode(sealed)).decode()
