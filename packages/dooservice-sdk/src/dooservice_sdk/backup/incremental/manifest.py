"""What a backup made of a dump and a file list says about itself.

`files` maps every filestore file the environment had to its size, by the name Odoo
gave it: its content's digest. Restoring the backup leaves the filestore holding
exactly those, so a backup of last week brings back last week's files and no others.

`vault` is where the vault keeps those files, when this backup also went there.
"""

from __future__ import annotations

import msgspec

from .place import FilesPlace


class Manifest(msgspec.Struct):
    format: int
    odoo_version: str
    database: str
    with_filestore: bool
    files: dict[str, int] = msgspec.field(default_factory=dict)
    skipped: int = 0
    vault: FilesPlace | None = None

    def encoded(self) -> bytes:
        return msgspec.json.encode(self)

    @classmethod
    def decoded(cls, data: bytes) -> Manifest:
        return msgspec.json.decode(data, type=cls)
