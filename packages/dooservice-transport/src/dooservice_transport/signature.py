"""The signature that proves the platform published a manifest.

The private half of the key signs in the release workflow. The public halves are here,
more than one so that a new key can be added a release before the old one is retired.
"""

from __future__ import annotations

import base64
import binascii

import msgspec
import nacl.exceptions
import nacl.signing

from .errors import ReleaseSignatureError
from .manifest import ReleaseManifest

RELEASE_PUBLIC_KEYS = ("xpTjMWnD7WWkNeFds6UNqSKnS7Gvifzzp3/znD/ougg=",)


class ReleaseSignature:
    """Signing a manifest, and accepting one only when a trusted key signed it."""

    @staticmethod
    def sign(document: bytes, seed: str) -> str:
        """The signature of the exact bytes of a manifest, in base64."""
        key = nacl.signing.SigningKey(base64.b64decode(seed.strip()))
        return base64.b64encode(key.sign(document).signature).decode()

    @staticmethod
    def verify(document: bytes, signature: str, keys: tuple[str, ...] = RELEASE_PUBLIC_KEYS) -> ReleaseManifest:
        """The manifest those bytes describe, if one of `keys` signed them."""
        try:
            raw_signature = base64.b64decode(signature.strip(), validate=True)
        except (binascii.Error, ValueError) as unreadable:
            raise ReleaseSignatureError("the signature is not base64") from unreadable
        for key in keys:
            try:
                nacl.signing.VerifyKey(base64.b64decode(key)).verify(document, raw_signature)
            except (nacl.exceptions.BadSignatureError, ValueError):
                continue
            try:
                return msgspec.json.decode(document, type=ReleaseManifest)
            except msgspec.DecodeError as malformed:
                raise ReleaseSignatureError(f"signed, but not a manifest: {malformed}") from malformed
        raise ReleaseSignatureError("no trusted key signed it")
