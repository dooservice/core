"""Everything one build borrows, set up in order and given back whatever happened.

The scratch database first, then the working copy lent as to a console, the
environment's one AI slot, and the operator container. Taken down the other way round:
the container goes before the copy is taken back, and the scratch database last.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import contextlib
from pathlib import Path

from dooservice_docker import DockerClient

from ...console.holds import EnvironmentHolds
from ...console.sidecar import OperatorWorkspace
from ...console.working_copy import WorkingCopyGuard
from .scratch import ScratchDatabase
from .session import BuildSession


class BuildWorkshop:
    def __init__(
        self,
        docker: DockerClient,
        holds: EnvironmentHolds,
        scratch: ScratchDatabase,
        addons_dir: Path,
        remote_url: str | None,
    ) -> None:
        self.docker = docker
        self.holds = holds
        self.scratch = scratch
        self.guard = WorkingCopyGuard(addons_dir)
        self.remote_url = remote_url

    @contextlib.asynccontextmanager
    async def open(self, workspace: OperatorWorkspace, control_dir: Path) -> AsyncIterator[BuildSession]:
        environment_id, name = workspace.environment_id, self.scratch.names.session
        await self.scratch.create()
        try:
            await self.holds.acquire(environment_id, name, lambda: asyncio.to_thread(self.guard.lend))
            try:
                self.holds.claim_ai(environment_id, name)
                session = BuildSession(self.docker, name, control_dir, workspace)
                try:
                    await session.start()
                    yield session
                finally:
                    await session.stop()
                    self.holds.release_ai(environment_id, name)
            finally:
                await self.holds.release(environment_id, name, self.reclaim)
        finally:
            await self.scratch.drop()

    async def reclaim(self) -> None:
        await asyncio.to_thread(self.guard.reclaim, self.remote_url)
