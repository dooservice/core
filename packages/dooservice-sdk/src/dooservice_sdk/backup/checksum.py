"""The fingerprint of a backup file, taken once when it is made.

A zip that reads back whole is not necessarily the zip that was made: a part that
arrived truncated and was never noticed, or a file swapped on a disk, still opens. The
SHA-256 written down at creation is what a restore and a restore test compare against.
"""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path


class Fingerprint:
    @staticmethod
    def of(path: Path) -> str:
        with path.open("rb") as handle:
            return hashlib.file_digest(handle, "sha256").hexdigest()

    @classmethod
    async def taken(cls, path: Path) -> str:
        """Off the event loop: a seven-gigabyte file takes a while to read."""
        return await asyncio.to_thread(cls.of, path)

    @classmethod
    async def matches(cls, path: Path, expected: str) -> bool:
        """True when nothing was recorded to compare with: backups older than the checksum
        have none, and refusing them all would refuse every restore of last month."""
        return not expected or await cls.taken(path) == expected
