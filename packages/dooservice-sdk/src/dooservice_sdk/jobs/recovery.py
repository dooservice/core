"""The jobs a previous run of the agent never ended, settled when it starts again.

A job cut off by a restart has not failed in any way it could report: it simply stopped.
Left alone it shows as running for ever, and what it had created stays on the server. Here
each one is settled once: an environment it had finished saving is reported as created,
anything else it was creating is taken away, and the job is reported as failed.

An entry is only removed once its job has been reported, so a restart with the
orchestrator out of reach settles it on the next one.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
import logging
from pathlib import Path
from typing import Protocol

from dooservice_db_agent import EnvironmentRepository
from dooservice_models import Environment, EnvironmentNotFoundError
from dooservice_protocol import AGENT_RESTARTED, Failure, FailureCode

from .journal import JobJournal, JournalEntry

log = logging.getLogger(__name__)


CompletedFn = Callable[[str, dict], Awaitable[None]]
FailedFn = Callable[[str, Failure], Awaitable[None]]


class Undoing(Protocol):
    async def undo(self, environment: Environment, files: list[str] | None = None) -> list[str]: ...


class CutOffJobs:
    def __init__(self, rollback: Undoing, journal: JobJournal) -> None:
        self.rollback = rollback
        self.journal = journal

    async def settle(self, on_completed: CompletedFn, on_failed: FailedFn) -> None:
        for entry in self.journal.cut_off():
            try:
                await self.settle_one(entry, on_completed, on_failed)
            except Exception:
                log.exception("Could not settle job %s (%s), cut off by a restart", entry.job_id, entry.kind)
                continue
            self.journal.close(entry.job_id)

    async def settle_one(self, entry: JournalEntry, on_completed: CompletedFn, on_failed: FailedFn) -> None:
        environment = entry.creating
        if environment is not None and await self.saved(environment):
            log.info("Job %s had already created %s before the restart", entry.job_id, environment.name)
            result = {"environment_id": str(environment.id), "name": environment.name, "pending_submodules": []}
            await on_completed(entry.job_id, result)
            return
        detail = await self.undo(entry, environment)
        await on_failed(entry.job_id, Failure(detail=detail, code=FailureCode.AGENT_RESTARTED))

    async def undo(self, entry: JournalEntry, environment: Environment | None) -> str:
        """Take away what the job was creating, and say so in its error's detail."""
        if environment is None:
            for leftover in entry.files:
                Path(leftover).unlink(missing_ok=True)
            log.warning("Job %s (%s) was cut off by a restart", entry.job_id, entry.kind)
            return f"{AGENT_RESTARTED}."
        left = await self.rollback.undo(environment, entry.files)
        log.warning("Job %s (%s) was cut off by a restart; %s rolled back", entry.job_id, entry.kind, environment.name)
        if left:
            return f"{AGENT_RESTARTED}; {environment.name} was rolled back except its {', '.join(left)}."
        return f"{AGENT_RESTARTED}; everything it had created for {environment.name} was removed."

    @staticmethod
    async def saved(environment: Environment) -> bool:
        try:
            await EnvironmentRepository.get(environment.id)
        except EnvironmentNotFoundError:
            return False
        return True
