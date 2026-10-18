"""The file a backup made of a dump and a file list is kept as: a plain tar of the two.

Not compressed again: the dump already is, and the list is small. Its SHA-256 is taken
as it is written, so the file is read once instead of twice.
"""

from __future__ import annotations

from collections.abc import Buffer
import hashlib
import io
from pathlib import Path
import shutil
import tarfile
from typing import BinaryIO

from dooservice_protocol import ARCHIVE_SUFFIX

from .constants import ARCHIVE_DUMP, ARCHIVE_MANIFEST
from .manifest import Manifest


class HashingWriter(io.RawIOBase):
    def __init__(self, handle: BinaryIO) -> None:
        super().__init__()
        self.handle = handle
        self.digest = hashlib.sha256()

    def writable(self) -> bool:
        return True

    def write(self, data: Buffer) -> int:
        chunk = bytes(data)
        self.digest.update(chunk)
        return self.handle.write(chunk)


class BackupArchive:
    def __init__(self, path: Path) -> None:
        self.path = path

    @staticmethod
    def holds(name: str) -> bool:
        """Whether a backup's file name or key is one of these rather than a zip."""
        return name.endswith(ARCHIVE_SUFFIX)

    def write(self, manifest: Manifest, dump: Path) -> str:
        """Write the archive and say its SHA-256."""
        listed = self.path.with_name(f"{self.path.name}.{ARCHIVE_MANIFEST}")
        listed.write_bytes(manifest.encoded())
        try:
            with self.path.open("wb") as handle:
                writer = HashingWriter(handle)
                with tarfile.open(fileobj=writer, mode="w|") as packed:
                    packed.add(listed, ARCHIVE_MANIFEST)
                    packed.add(dump, ARCHIVE_DUMP)
        finally:
            listed.unlink(missing_ok=True)
        return writer.digest.hexdigest()

    def manifest(self) -> Manifest:
        with tarfile.open(self.path) as packed:
            member = packed.extractfile(ARCHIVE_MANIFEST)
            if member is None:
                raise FileNotFoundError(ARCHIVE_MANIFEST)
            return Manifest.decoded(member.read())

    def extract_dump(self, target: Path) -> None:
        with tarfile.open(self.path) as packed:
            member = packed.extractfile(ARCHIVE_DUMP)
            if member is None:
                raise FileNotFoundError(ARCHIVE_DUMP)
            with target.open("wb") as handle:
                shutil.copyfileobj(member, handle)

    def whole(self) -> bool:
        """Both members are there and the tar reads to its end."""
        with tarfile.open(self.path) as packed:
            return {ARCHIVE_MANIFEST, ARCHIVE_DUMP} <= set(packed.getnames())
