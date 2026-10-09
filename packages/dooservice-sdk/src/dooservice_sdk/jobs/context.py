from __future__ import annotations

from collections.abc import Awaitable, Callable
import contextlib
from pathlib import Path
from uuid import UUID

from dooservice_git.checkout import Reading
import msgspec

from dooservice_models import Environment

from ..console import ConsoleManager
from ..sdk import DooServiceSDK
from ..sealing import Sealing
from .journal import JobJournal
from .scheduler import BackupSchedulerProtocol

ProgressFn = Callable[[str, int], Awaitable[None]]


class JobContext(msgspec.Struct):
    args:      dict
    sdk:       DooServiceSDK
    progress:  ProgressFn
    scheduler: BackupSchedulerProtocol | None = None
    consoles:  ConsoleManager | None = None
    journal:   JobJournal | None = None
    job_id:    str = ""
    leftovers: list[str] = msgspec.field(default_factory=list)

    def creating(self, environment: Environment) -> None:
        """Say which environment this job brings into existence, so a restart that cuts
        it off still knows what to take away."""
        if self.journal is not None:
            self.journal.creating(self.job_id, environment)

    def leaving(self, path: Path) -> None:
        """A file this job leaves on disk until it ends, removed if it does not end well."""
        self.leftovers.append(str(path))
        if self.journal is not None:
            self.journal.leaving(self.job_id, path)

    def changing_code(self, environment_id: str) -> contextlib.AbstractAsyncContextManager:
        """Wrap work that rewrites an environment's code, so open consoles and it never overlap."""
        if self.consoles is None:
            return contextlib.nullcontext()
        return self.consoles.holds.deploying(str(UUID(environment_id)))

    def reading(self) -> Reading:
        """What this job reads repositories with: the token it brought, opened in memory,
        for the repositories it names, and a key for everything else."""
        return Reading(
            token=Sealing(self.sdk.config.data_dir).open(self.args.get("sealed_token", "")),
            token_repos=list(self.args.get("token_repos", [])),
        )
