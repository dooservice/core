"""Proving a backup restores, without touching the environment it came from.

A backup nobody has restored is a hope. This loads one into a PostgreSQL of its own, inside
a container with no network and no credentials, counts what came back and throws it all
away. A backup can be uploaded, so what it holds is never run against the server's database.

It needs room: the dump unpacked, and the database it becomes, about three times the
dump. A server without that room says so and is skipped rather than filled.
"""

from __future__ import annotations

from pathlib import Path
import shutil
import uuid

import msgspec

from dooservice_models import POSTGRES_IMAGE, Backup

from .constants import ABSENT_ROLE, HARMLESS, SANDBOX_ENV, SCRIPT, SHOWN_ERRORS, WORK_DIR
from .restore_test_dump import RestoreTestDump
from .service import BackupService


class Verdict(msgspec.Struct):
    backup_id: str
    ok: bool = False
    skipped: str = ""
    tables: int = 0
    users: int = 0
    errors: int = 0
    detail: str = ""


class BackupVerification:
    def __init__(self, backups: BackupService) -> None:
        self.backups = backups

    async def verify(self, backup: Backup) -> Verdict:
        verdict = Verdict(backup_id=str(backup.id))
        path, fetched = await self.backups.fetch(backup)
        work = path.parent / f"verify-{backup.id.hex[:12]}"
        try:
            await self.backups.ensure_whole(path, bool(backup.sha256))
            script, skipped = await RestoreTestDump.taken(path, work)
            if skipped:
                verdict.skipped = skipped
                return verdict
            await self.load(work, verdict, script)
        finally:
            shutil.rmtree(work, ignore_errors=True)
            if fetched:
                path.unlink(missing_ok=True)
        return verdict

    async def load(self, work: Path, verdict: Verdict, script: str = SCRIPT) -> None:
        """Restore the dump into the test's own PostgreSQL; its folder is only read."""
        name = f"verify_{uuid.uuid4().hex[:12]}"
        result = await self.backups.docker.run_sealed(
            image=self.backups.pins.infrastructure("postgres", POSTGRES_IMAGE),
            command=["sh", "-c", script.format(name=name, harmless=HARMLESS, absent=ABSENT_ROLE, shown=SHOWN_ERRORS)],
            env=SANDBOX_ENV,
            volumes={str(work): f"{WORK_DIR}:ro"},
        )
        figures = self.figures(result.output)
        verdict.errors = figures.get("errors", 0)
        verdict.tables = figures.get("tables", 0)
        verdict.users = figures.get("users", 0)
        verdict.ok = verdict.errors == 0 and verdict.tables > 0 and verdict.users > 0
        verdict.detail = "" if verdict.ok else self.why(result.output)

    @staticmethod
    def figures(output: str) -> dict[str, int]:
        found: dict[str, int] = {}
        for line in output.splitlines():
            key, _, value = line.strip().partition("=")
            if key in ("errors", "tables", "users") and value.strip().isdigit():
                found[key] = int(value)
        return found

    @staticmethod
    def why(output: str) -> str:
        """What made it fail: the errors the restore gave, or the end of what it said."""
        errors = [line.removeprefix("error: ") for line in output.splitlines() if line.startswith("error: ")]
        return ("\n".join(errors) or output.strip())[-500:]
