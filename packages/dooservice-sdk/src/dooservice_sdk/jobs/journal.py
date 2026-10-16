"""The jobs this agent is running, written down so a restart does not forget them.

A job lives in the agent's memory, and a restart — an update, a crash, the server going
down — takes it with it: the job never reports, and what it had created stays on the
server with nobody to remove it. Each job therefore leaves an entry here when it starts,
says in it what it is creating as it goes, and removes it when it ends. An entry still
here when the agent starts is a job that was cut off.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import msgspec

from dooservice_models import Environment

log = logging.getLogger(__name__)


class JournalEntry(msgspec.Struct):
    job_id: str
    kind: str
    creating: Environment | None = None
    files: list[str] = msgspec.field(default_factory=list)


class JobJournal:
    def __init__(self, data_dir: Path) -> None:
        self.folder = data_dir / "jobs" / "running"

    def path_of(self, job_id: str) -> Path:
        return self.folder / f"{job_id}.json"

    def open(self, job_id: str, kind: str) -> None:
        self.write(JournalEntry(job_id=job_id, kind=kind))

    def creating(self, job_id: str, environment: Environment) -> None:
        """The environment this job is bringing into existence, to take away if it is cut off."""
        entry = self.read(job_id)
        if entry is not None:
            self.write(msgspec.structs.replace(entry, creating=environment))

    def leaving(self, job_id: str, path: Path) -> None:
        """A file this job leaves behind until it ends, removed if it never does."""
        entry = self.read(job_id)
        if entry is not None:
            self.write(msgspec.structs.replace(entry, files=[*entry.files, str(path)]))

    def close(self, job_id: str) -> None:
        self.path_of(job_id).unlink(missing_ok=True)

    def read(self, job_id: str) -> JournalEntry | None:
        try:
            return msgspec.json.decode(self.path_of(job_id).read_bytes(), type=JournalEntry)
        except (OSError, msgspec.DecodeError):
            return None

    def open_jobs(self) -> list[str]:
        """The jobs running right now, by id."""
        return [path.stem for path in self.folder.glob("*.json")] if self.folder.exists() else []

    def cut_off(self) -> list[JournalEntry]:
        """The jobs a previous run of the agent started and never ended. An entry that
        cannot be read is dropped: there is nothing it could still tell."""
        if not self.folder.exists():
            return []
        entries = []
        for path in sorted(self.folder.glob("*.json")):
            entry = self.read(path.stem)
            if entry is None:
                log.warning("Dropping an unreadable job journal entry %s", path.name)
                path.unlink(missing_ok=True)
            else:
                entries.append(entry)
        return entries

    def write(self, entry: JournalEntry) -> None:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            staged = self.path_of(entry.job_id).with_suffix(".tmp")
            staged.write_bytes(msgspec.json.encode(entry))
            os.replace(staged, self.path_of(entry.job_id))
        except OSError:
            log.warning("Could not write the journal entry of job %s", entry.job_id, exc_info=True)
