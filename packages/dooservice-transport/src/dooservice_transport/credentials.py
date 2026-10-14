"""The `.creds` document, and the one place that knows its shape.

A NATS credential is a small text file carrying two things: the user JWT the
orchestrator signed, and the nkey seed that proves the holder owns it. The
orchestrator builds it, the agent reads it, and both have to agree on the format
exactly — they ship as separate releases, so a copy that drifts is a copy that
breaks the other side in production and nowhere else.

They did drift, before this module existed: two `read_jwt` under the same name,
one accepting a bare JWT and raising, the other refusing it and returning None.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
from pathlib import Path

import nacl.exceptions
import nacl.signing
import nkeys

JWT_HEADER = "-----BEGIN NATS USER JWT-----"
JWT_FOOTER = "------END NATS USER JWT------"
SEED_HEADER = "-----BEGIN USER NKEY SEED-----"
SEED_FOOTER = "------END USER NKEY SEED------"

# Anyone who can read the file can be the identity in it.
CREDS_MODE = 0o600


class CredentialsFile:
    """A NATS credentials file: written, read and proven."""

    @staticmethod
    def render(jwt: str, seed: str) -> str:
        """Build the document, in the layout every NATS client expects."""
        return (
            f"{JWT_HEADER}\n"
            f"{jwt}\n"
            f"{JWT_FOOTER}\n\n"
            "************************* IMPORTANT *************************\n"
            "NKEY Seed printed below can be used to sign and prove identity.\n"
            "NKEYs are sensitive and should be treated as secrets.\n\n"
            f"{SEED_HEADER}\n"
            f"{seed}\n"
            f"{SEED_FOOTER}\n\n"
            "*************************************************************\n"
        )

    @staticmethod
    def read_jwt(document: str) -> str | None:
        """The JWT half, or None if there is not one.

        A bare JWT is accepted as itself, so an agent asking for a replacement can send
        the half that identifies it without shipping the seed that would let anyone be
        it — that never needs to leave the machine.

        Returns rather than raises: whether a missing JWT is an error depends on who is
        asking, and that is the caller's judgement, not this module's.
        """
        lines = document.strip().splitlines()
        if len(lines) == 1:
            return lines[0].strip() or None

        inside = False
        for line in lines:
            if line.startswith(JWT_HEADER[:20]):
                inside = True
                continue
            if inside:
                if line.startswith("---"):
                    break
                if line.strip():
                    return line.strip()
        return None

    @staticmethod
    def expires_at(jwt: str) -> int | None:
        """The `exp` claim, read without verifying anything.

        Deciding whether to ask for a replacement does not need the signature checked —
        the server does that, and it is the only one that can. This is for planning, not
        for trust.
        """
        expiry = CredentialsFile.claims_of(jwt).get("exp")
        return expiry if isinstance(expiry, int) else None

    @staticmethod
    def claims_of(jwt: str) -> dict:
        """The JWT's payload, read without verifying anything. Empty when unreadable."""
        try:
            body = jwt.split(".")[1]
            claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        except (IndexError, ValueError):
            return {}
        return claims if isinstance(claims, dict) else {}

    @staticmethod
    def grants(jwt: str) -> tuple[set[str], set[str]]:
        """What this identity may publish and subscribe to, as the server will enforce it.

        For a client deciding what to advertise, not for trust: an agent that claims a
        capability its connection cannot use would offer a console that opens and then
        never draws anything.
        """
        permissions = CredentialsFile.claims_of(jwt).get("nats", {})
        publish = set(permissions.get("pub", {}).get("allow", []))
        subscribe = set(permissions.get("sub", {}).get("allow", []))
        return publish, subscribe

    @staticmethod
    def write(path: Path, document: str) -> None:
        """Store it: never briefly world-readable, never briefly half-written.

        Created private rather than chmod'ed afterwards, and swapped into place with a
        rename. An agent interrupted mid-write would otherwise hold half a credentials
        file, and an agent that cannot connect is one nobody can reach to fix.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        staged = path.with_name(f"{path.name}.new")
        descriptor = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, CREDS_MODE)
        try:
            with os.fdopen(descriptor, "w") as handle:
                handle.write(document)
                handle.flush()
                os.fsync(handle.fileno())
        except BaseException:
            staged.unlink(missing_ok=True)
            raise
        os.replace(staged, path)

    @staticmethod
    def read_seed(document: str) -> str | None:
        """The seed half of a `.creds` document, or None if there is not one."""
        inside = False
        for line in document.strip().splitlines():
            if line.startswith(SEED_HEADER[:20]):
                inside = True
                continue
            if inside:
                if line.startswith("---"):
                    break
                if line.strip():
                    return line.strip()
        return None

    @staticmethod
    def prove_possession(document: str, moment: int) -> tuple[str, str] | None:
        """A moment and its signature with the seed: proof of holding the credential.

        The JWT alone is the public half of an identity; it travels in every connection.
        Signing the moment with the seed, which never leaves the machine, shows the one
        asking for a new identity is the one that held the old one.
        """
        seed = CredentialsFile.read_seed(document)
        if seed is None:
            return None
        nonce = str(moment)
        signature = nkeys.from_seed(seed.encode()).sign(nonce.encode())
        return nonce, base64.urlsafe_b64encode(signature).decode()

    @staticmethod
    def possession_holds(jwt: str, nonce: str, signature: str) -> bool:
        """Whether `signature` is the seed of the user this JWT names, signing `nonce`."""
        subject = str(CredentialsFile.claims_of(jwt).get("sub", ""))
        try:
            raw = base64.b32decode(subject + "=" * (-len(subject) % 8))[1:-2]
            nacl.signing.VerifyKey(raw).verify(nonce.encode(), base64.urlsafe_b64decode(signature))
        except (ValueError, binascii.Error, nacl.exceptions.BadSignatureError, nacl.exceptions.ValueError):
            return False
        return True
