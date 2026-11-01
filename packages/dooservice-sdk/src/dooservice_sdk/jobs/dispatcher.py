from __future__ import annotations

from collections.abc import Awaitable, Callable
import logging
import time

from dooservice_protocol import Failure

from ..console import ConsoleManager
from ..environments.rollback import EnvironmentRollback
from ..sdk import DooServiceSDK
from ..status import JobStatus
from .context import JobContext
from .errors import UnknownJobKindError
from .failures import JobFailures
from .journal import JobJournal
from .recovery import CutOffJobs
from .registry import JOBS
from .scheduler import BackupSchedulerProtocol

log = logging.getLogger(__name__)

ReportProgressFn = Callable[[str, str, int], Awaitable[None]]
ReportCompletedFn = Callable[[str, dict], Awaitable[None]]
ReportFailedFn = Callable[[str, Failure], Awaitable[None]]


class WorkflowDispatcher:
    def __init__(
        self,
        sdk: DooServiceSDK,
        scheduler: BackupSchedulerProtocol | None = None,
        consoles: ConsoleManager | None = None,
    ) -> None:
        self.sdk = sdk
        self.scheduler = scheduler
        self.consoles = consoles
        self.journal = JobJournal(sdk.config.data_dir)
        self.running: dict[str, str] = {}
        self.on_change: Callable[[], None] = lambda: None

    async def settle_cut_off(self, on_completed: ReportCompletedFn, on_failed: ReportFailedFn) -> None:
        """Report, and roll back, the jobs the previous run of this agent never ended."""
        await CutOffJobs(EnvironmentRollback(self.sdk.environments), self.journal).settle(on_completed, on_failed)

    async def handle_sync(self, kind: str, args: dict) -> dict:
        handler_class = JOBS.get(kind)
        if handler_class is None:
            raise UnknownJobKindError(kind)
        ctx = JobContext(
            args=args,
            sdk=self.sdk,
            progress=NoProgress.noop_progress,
            scheduler=self.scheduler,
            consoles=self.consoles,
            journal=self.journal,
        )
        return await handler_class().run(ctx)

    async def run(
        self,
        job_id: str,
        kind: str,
        args: dict,
        on_progress: ReportProgressFn,
        on_completed: ReportCompletedFn,
        on_failed: ReportFailedFn,
    ) -> None:
        handler_class = JOBS.get(kind)
        if handler_class is None:
            log.warning("No handler for job kind '%s'", kind)
            await on_failed(job_id, JobFailures.of(UnknownJobKindError(kind)))
            return

        status = JobStatus(self.sdk.status, kind, args)

        async def progress(stage: str, pct: int) -> None:
            await status.progress(stage, pct)
            await on_progress(job_id, stage, pct)

        ctx = JobContext(
            args=args,
            sdk=self.sdk,
            progress=progress,
            scheduler=self.scheduler,
            consoles=self.consoles,
            journal=self.journal,
            job_id=job_id,
        )
        started_at = time.monotonic()
        self.running[job_id] = kind
        self.journal.open(job_id, kind)
        self.on_change()
        try:
            await status.begin()
            result = await handler_class().run(ctx)
            log.info("Job completed: %s (%.1fs)", kind, time.monotonic() - started_at)
            await on_completed(job_id, result)
        except Exception as error:
            log.error("Job failed: %s — %s", kind, error)
            await on_failed(job_id, JobFailures.of(error))
        finally:
            status.end()
            self.running.pop(job_id, None)
            self.on_change()
        self.journal.close(job_id)


class NoProgress:
    """Progress nobody listens to."""

    @staticmethod
    async def noop_progress(stage: str, pct: int) -> None:
        pass
