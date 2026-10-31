"""Proof that a request to the orchestrator comes from whoever holds an agent's NATS key.

An agent's JWT travels in every NATS connection and in every HTTP request it makes, so
holding one proves nothing. Each request also carries a signature, by the seed of the
key the JWT names, over what it is: the method, the path, the moment and a digest of the
body. The orchestrator checks it against the key it has on file for that agent, and
refuses a moment more than a few minutes from its own clock.
"""

from __future__ import annotations

import base64
import binascii
import hashlib

import nkeys

from .constants import SIGNATURE_HEADER, SIGNATURE_WINDOW_SECONDS, SIGNED_AT_HEADER
from .user_key import UserPublicKey


class RequestSignature:
    @staticmethod
    def message(method: str, path: str, signed_at: str, body: bytes) -> bytes:
        return "\n".join([method.upper(), path, signed_at, hashlib.sha256(body).hexdigest()]).encode()

    @staticmethod
    def headers(seed: str, method: str, path: str, body: bytes, now: int) -> dict[str, str]:
        signed_at = str(now)
        signature = nkeys.from_seed(seed.encode()).sign(RequestSignature.message(method, path, signed_at, body))
        return {SIGNED_AT_HEADER: signed_at, SIGNATURE_HEADER: base64.urlsafe_b64encode(signature).decode()}

    @staticmethod
    def verifies(
        public_key: str, method: str, path: str, signed_at: str, signature: str, body: bytes, now: int
    ) -> bool:
        if not signed_at.isdigit() or abs(now - int(signed_at)) > SIGNATURE_WINDOW_SECONDS:
            return False
        try:
            key = UserPublicKey(public_key)
            raw = base64.urlsafe_b64decode(signature)
        except (nkeys.ErrInvalidPublicKey, binascii.Error, ValueError):
            return False
        return key.signed(RequestSignature.message(method, path, signed_at, body), raw)
