from __future__ import annotations

from collections.abc import Awaitable, Callable
import contextlib
from uuid import UUID

import msgspec

from ..cases.manager import CaseManager
from ..console import ConsoleManager
from ..sdk import DooServiceSDK
from .scheduler import BackupSchedulerProtocol

ProgressFn = Callable[[str, int], Awaitable[None]]


class JobContext(msgspec.Struct):
    args:      dict
    sdk:       DooServiceSDK
    progress:  ProgressFn
    scheduler: BackupSchedulerProtocol | None = None
    consoles:  ConsoleManager | None = None
    cases:     CaseManager | None = None

    def changing_code(self, environment_id: str) -> contextlib.AbstractAsyncContextManager:
        """Wrap work that rewrites an environment's code, so open consoles and it never overlap."""
        if self.consoles is None:
            return contextlib.nullcontext()
        return self.consoles.holds.deploying(str(UUID(environment_id)))
