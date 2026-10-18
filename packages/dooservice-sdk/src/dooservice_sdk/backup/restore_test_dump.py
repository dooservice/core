"""The dump a restore test loads, taken out of the backup next to it.

From a zip, Odoo's `dump.sql`, loaded with `psql`; from a backup made of a dump and a
file list, its custom-format dump, loaded with `pg_restore`. Either way only when the
disk has room for it and the database it becomes; otherwise the reason it was skipped.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import shutil
import zipfile

from .constants import DUMP_ROOM_NEEDED, DUMP_SCRIPT, ROOM_NEEDED, SCRIPT
from .incremental.archive import BackupArchive
from .incremental.constants import ARCHIVE_DUMP


class RestoreTestDump:
    @staticmethod
    async def taken(path: Path, work: Path) -> tuple[str, str]:
        """The script that loads it, and why it is skipped when it is."""
        if BackupArchive.holds(path.name):
            return await RestoreTestDump.from_archive(path, work)
        return RestoreTestDump.from_zip(path, work)

    @staticmethod
    async def from_archive(path: Path, work: Path) -> tuple[str, str]:
        work.mkdir(exist_ok=True)
        dump = work / ARCHIVE_DUMP
        await asyncio.to_thread(BackupArchive(path).extract_dump, dump)
        needed = dump.stat().st_size * DUMP_ROOM_NEEDED
        if shutil.disk_usage(path.parent).free < needed:
            return DUMP_SCRIPT, f"needs {needed // 1024**3 + 1} GB free"
        return DUMP_SCRIPT, ""

    @staticmethod
    def from_zip(path: Path, work: Path) -> tuple[str, str]:
        with zipfile.ZipFile(path) as archive:
            unpacked = archive.getinfo("dump.sql").file_size
            if shutil.disk_usage(path.parent).free < unpacked * ROOM_NEEDED:
                return SCRIPT, f"needs {unpacked * ROOM_NEEDED // 1024**3 + 1} GB free"
            work.mkdir(exist_ok=True)
            archive.extract("dump.sql", work)
        return SCRIPT, ""
