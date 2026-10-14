"""Proving a backup restores, without touching the environment it came from.

A backup nobody has restored is a hope. This loads one into a database of its own,
straight into PostgreSQL rather than through the pooler, counts what came back, and
drops it. The environment, its database and its filestore are never involved.

It needs room: the dump unpacked, and the database it becomes, about three times the
dump. A server without that room says so and is skipped rather than filled.
"""

from __future__ import annotations

from pathlib import Path
import shutil
import uuid
import zipfile

import msgspec

from dooservice_models import (
    DOOSERVICE_NETWORK_NAME,
    POSTGRES_CONTAINER_NAME,
    POSTGRES_IMAGE,
    POSTGRES_SUPERUSER,
    Backup,
)

from ..bootstrap.postgres import PostgresProvisioning
from .constants import HARMLESS, ROOM_NEEDED, SCRIPT, SHOWN_ERRORS, WORK_DIR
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
    def __init__(self, backups: BackupService, superuser_password: str) -> None:
        self.backups = backups
        self.superuser_password = superuser_password

    async def verify(self, backup: Backup) -> Verdict:
        verdict = Verdict(backup_id=str(backup.id))
        path, fetched = await self.backups.fetch(backup)
        work = path.parent / f"verify-{backup.id.hex[:12]}"
        try:
            self.backups.ensure_whole(path)
            with zipfile.ZipFile(path) as archive:
                unpacked = archive.getinfo("dump.sql").file_size
                if shutil.disk_usage(path.parent).free < unpacked * ROOM_NEEDED:
                    verdict.skipped = f"needs {unpacked * ROOM_NEEDED // 1024**3 + 1} GB free"
                    return verdict
                work.mkdir(exist_ok=True)
                archive.extract("dump.sql", work)
            await self.load(work, verdict)
        finally:
            shutil.rmtree(work, ignore_errors=True)
            if fetched:
                path.unlink(missing_ok=True)
        return verdict

    async def load(self, work: Path, verdict: Verdict) -> None:
        """Restore the dump into a database of its own, signed in over the network.

        The one connection on the platform that uses the superuser's password, so the
        role is given the configured password first: a server whose role was created
        with another one failed every test with "password authentication failed".
        """
        name = f"verify_{uuid.uuid4().hex[:12]}"
        await PostgresProvisioning(self.backups.docker).set_superuser_password(self.superuser_password)
        result = await self.backups.docker.run_ephemeral(
            image=self.backups.pins.infrastructure("postgres", POSTGRES_IMAGE),
            command=["sh", "-c", SCRIPT.format(name=name, harmless=HARMLESS, shown=SHOWN_ERRORS)],
            env={
                "PGHOST": POSTGRES_CONTAINER_NAME,
                "PGUSER": POSTGRES_SUPERUSER,
                "PGPASSWORD": self.superuser_password,
            },
            network=DOOSERVICE_NETWORK_NAME,
            volumes={str(work): WORK_DIR},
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
