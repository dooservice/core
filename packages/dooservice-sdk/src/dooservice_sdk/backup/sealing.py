"""Sealing a backup part by part as it is uploaded, when the orchestrator asks for it.

The orchestrator sends the organization's key with the upload when the platform seals
backups, and never for a customer's own bucket: what goes there is theirs to read. The
key is used for this upload and kept nowhere.
"""

from __future__ import annotations

import base64
import os

from dooservice_transport.constants import PREFIX_BYTES
from dooservice_transport.sealed_backup import BackupSeal


class PartSealer:
    def __init__(self, key: str, part_size: int, parts: int) -> None:
        self.seal = BackupSeal(base64.b64decode(key))
        self.prefix = os.urandom(PREFIX_BYTES)
        self.part_size = part_size
        self.parts = parts

    def part(self, number: int, chunk: bytes) -> bytes:
        sealed = self.seal.seal(self.prefix, number - 1, chunk, last=number == self.parts)
        return BackupSeal.header(self.part_size, self.prefix) + sealed if number == 1 else sealed
