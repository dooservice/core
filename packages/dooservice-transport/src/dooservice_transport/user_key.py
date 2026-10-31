"""A NATS user key made on the machine that uses it, and its public half read back.

The orchestrator used to make an agent's key and send the seed over the bus every week.
Now the agent makes its own once and keeps the seed beside its credentials; what it
shows is the public half, which the orchestrator signs a JWT for. The seed never leaves
the machine, so nothing on the wire is enough to be the agent.

`UserPublicKey` is the counterpart of Go's `nkeys.FromPublicKey`, which the Python
library lacks: base32 of a prefix byte, the ed25519 key and a CRC-16 over both. All three
are checked before the key is trusted with a signature.
"""

from __future__ import annotations

import base64
import binascii
import os
from pathlib import Path

import nacl.exceptions
import nacl.signing
import nkeys

from .constants import ED25519_KEY_BYTES, USER_SEED_BYTES
from .credentials import CredentialsFile


class UserPublicKey:
    def __init__(self, text: str) -> None:
        try:
            decoded = base64.b32decode(text + "=" * (-len(text) % 8))
        except binascii.Error as error:
            raise nkeys.ErrInvalidPublicKey from error
        payload, checksum = decoded[:-2], decoded[-2:]
        if (
            len(payload) != 1 + ED25519_KEY_BYTES
            or payload[0] != nkeys.PREFIX_BYTE_USER
            or nkeys.crc16_checksum(payload) != checksum
        ):
            raise nkeys.ErrInvalidPublicKey
        self.verify_key = nacl.signing.VerifyKey(payload[1:])

    def signed(self, data: bytes, signature: bytes) -> bool:
        try:
            self.verify_key.verify(data, signature)
        except nacl.exceptions.BadSignatureError:
            return False
        return True


class UserKey:
    """This machine's own NATS key, its seed kept at `seed_path` and nowhere else."""

    def __init__(self, seed_path: Path) -> None:
        self.seed_path = seed_path

    def exists(self) -> bool:
        return self.seed_path.exists()

    def ensure(self) -> str:
        """The public key, making the key pair the first time it is asked for."""
        if not self.seed_path.exists():
            seed = nkeys.encode_seed(os.urandom(USER_SEED_BYTES), nkeys.PREFIX_BYTE_USER).decode()
            CredentialsFile.write(self.seed_path, seed)
        return self.public_key()

    def seed(self) -> str:
        return self.seed_path.read_text().strip()

    def public_key(self) -> str:
        return nkeys.from_seed(self.seed().encode()).public_key.decode()

    def creds_for(self, jwt: str) -> str:
        """The `.creds` document for a JWT the orchestrator signed for this key."""
        return CredentialsFile.render(jwt, self.seed())

    def holds(self, document: str) -> bool:
        """Whether a `.creds` document is this key's: its JWT names this key."""
        jwt = CredentialsFile.read_jwt(document) or ""
        return self.exists() and CredentialsFile.claims_of(jwt).get("sub") == self.public_key()
