"""What open consoles keep other work from doing to an environment.

A console whose container has the working copy mounted holds that environment's
deploys: a deploy is root checking files out into a tree somebody else is writing, and
would reset uncommitted work under them besides. The hold lasts as long as the console.

Several consoles may share one environment's copy. It is lent when the first of them
opens and taken back when the last one closes, never in between: taking it back while
another console still writes in it is the race the whole arrangement exists to avoid.
The two never overlap either — a console opening while the last one is still being
cleaned up waits for the cleanup to finish.

Deploys go the other way too: a console does not open on an environment while a deploy
is checking files out in it.

An AI session also takes the environment's one AI slot, for as long as the tool runs:
two agents editing the same checkout would undo each other's work.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
import contextlib

from ..errors import AiSessionBusyError, EnvironmentBusyError, EnvironmentHeldError

Handover = Callable[[], Awaitable[None]]


class EnvironmentHolds:
    def __init__(self) -> None:
        self.holders: dict[str, set[str]] = {}
        self.ai: dict[str, str] = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self.deploys: dict[str, int] = {}

    def lock(self, environment_id: str) -> asyncio.Lock:
        return self.locks.setdefault(environment_id, asyncio.Lock())

    async def acquire(self, environment_id: str, session_id: str, lend: Handover) -> None:
        async with self.lock(environment_id):
            if self.deploys.get(environment_id):
                raise EnvironmentBusyError(environment_id)
            holders = self.holders.setdefault(environment_id, set())
            first = not holders
            holders.add(session_id)
            if first:
                try:
                    await lend()
                except BaseException:
                    del self.holders[environment_id]
                    raise

    async def release(self, environment_id: str, session_id: str, reclaim: Handover) -> None:
        """Let go, and take the copy back if nobody else is holding it.

        The hold goes whether or not taking the copy back works: a copy that could not be
        made safe is left where git refuses it, and holding deploys on top of that would
        only hide why they fail.
        """
        self.release_ai(environment_id, session_id)
        async with self.lock(environment_id):
            holders = self.holders.get(environment_id)
            if holders is None or session_id not in holders:
                return
            try:
                if len(holders) == 1:
                    await reclaim()
            finally:
                holders.discard(session_id)
                if not holders:
                    del self.holders[environment_id]

    def is_held(self, environment_id: str) -> bool:
        return bool(self.holders.get(environment_id))

    def check(self, environment_id: str) -> None:
        """For work that would change the environment's code: refuse while it is held."""
        if self.is_held(environment_id):
            raise EnvironmentHeldError(environment_id)

    @contextlib.asynccontextmanager
    async def deploying(self, environment_id: str) -> AsyncIterator[None]:
        """Around work that changes the environment's code: refused while held, and
        keeping consoles from opening until it is done."""
        async with self.lock(environment_id):
            self.check(environment_id)
            self.deploys[environment_id] = self.deploys.get(environment_id, 0) + 1
        try:
            yield
        finally:
            self.deploys[environment_id] -= 1
            if not self.deploys[environment_id]:
                del self.deploys[environment_id]

    def claim_ai(self, environment_id: str, session_id: str) -> None:
        owner = self.ai.get(environment_id)
        if owner is not None and owner != session_id:
            raise AiSessionBusyError()
        self.ai[environment_id] = session_id

    def release_ai(self, environment_id: str, session_id: str) -> None:
        if self.ai.get(environment_id) == session_id:
            del self.ai[environment_id]
