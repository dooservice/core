"""Odoo's master password, sealed so that nobody knows it.

Without `admin_passwd` Odoo falls back to `admin`, the first word every scanner tries. The
database manager is off (`list_db = False`), so nobody needs the password: each environment
gets the hash of a random secret that is thrown away, written in the form Odoo verifies
with passlib, so it is never in plain text either.
"""

from __future__ import annotations

import base64
import hashlib
import secrets

from ..constants import PASSWORD_BYTES
from .constants import MASTER_HASH_ROUNDS, MASTER_HASH_SCHEME, MASTER_SALT_BYTES


class MasterPassword:
    @staticmethod
    def sealed() -> str:
        salt = secrets.token_bytes(MASTER_SALT_BYTES)
        secret = secrets.token_bytes(PASSWORD_BYTES)
        digest = hashlib.pbkdf2_hmac("sha512", secret, salt, MASTER_HASH_ROUNDS)
        encoded = [MasterPassword.adapted_base64(part) for part in (salt, digest)]
        return f"${MASTER_HASH_SCHEME}${MASTER_HASH_ROUNDS}${encoded[0]}${encoded[1]}"

    @staticmethod
    def adapted_base64(raw: bytes) -> str:
        """passlib's base64: `.` instead of `+` and no padding."""
        return base64.b64encode(raw).decode().replace("+", ".").rstrip("=")
