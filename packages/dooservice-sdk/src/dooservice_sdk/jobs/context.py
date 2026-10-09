from __future__ import annotations

from collections.abc import Awaitable, Callable
import contextlib
from uuid import UUID

from dooservice_git.checkout import Reading
import msgspec

from ..console import ConsoleManager
from ..sdk import DooServiceSDK
from ..sealing import Sealing
from .scheduler import BackupSchedulerProtocol

ProgressFn = Callable[[str, int], Awaitable[None]]


class JobContext(msgspec.Struct):
    args:      dict
    sdk:       DooServiceSDK
    progress:  ProgressFn
    scheduler: BackupSchedulerProtocol | None = None
    consoles:  ConsoleManager | None = None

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
