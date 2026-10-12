"""Where a console session runs, and what it takes to set it up and take it down.

A session runs in an operator of its own, which needs its container, its socket and the
working copy lent to it first — and all of it given back after, in that order, whatever
happened in between. Nothing is left to hang up: the process goes with its container.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import shutil

from dooservice_docker import DockerClient
from dooservice_protocol import ConsoleTool

from .control import ControlServer
from .holds import EnvironmentHolds
from .sidecar import OperatorSidecar, OperatorWorkspace
from .working_copy import WorkingCopyGuard

log = logging.getLogger(__name__)
CHANGES_UNTIL_FILE = "changes-until"


class OperatorTarget:
    """A shell, Claude Code or opencode, in an operator container of the session's own."""

    def __init__(
        self,
        docker:      DockerClient,
        session_id:  str,
        tool:        ConsoleTool,
        workspace:   OperatorWorkspace,
        remote_url:  str | None,
        control_dir: Path,
        control:     ControlServer,
        holds:       EnvironmentHolds,
    ) -> None:
        self.docker      = docker
        self.session_id  = session_id
        self.tool        = tool
        self.workspace   = workspace
        self.remote_url  = remote_url
        self.control_dir = control_dir
        self.control     = control
        self.holds       = holds
        self.sidecar     = OperatorSidecar(docker, session_id, control_dir)
        self.guard       = WorkingCopyGuard(Path(workspace.addons_dir)) if workspace.addons_dir else None

    async def prepare(self) -> str:
        """Working copy, then socket, then container: nothing runs before it is safe to."""
        guard = self.guard
        if guard is not None:
            await self.holds.acquire(
                self.workspace.environment_id, self.session_id, lambda: asyncio.to_thread(guard.lend),
            )
        await self.control.start()
        return await self.sidecar.start(self.workspace, self.remote_url)

    def allow_changes(self, until: float) -> None:
        """Until when the session may change its database, in the file its tools read;
        written whole, then moved into place, so they never read half of it."""
        written = self.control_dir / CHANGES_UNTIL_FILE
        partial = written.with_suffix(".partial")
        partial.write_text(f"{until:.0f}\n")
        partial.chmod(0o644)
        partial.replace(written)

    def command(self) -> list[str]:
        match self.tool:
            case ConsoleTool.CLAUDE:
                return ["claude"]
            case ConsoleTool.OPENCODE:
                return ["opencode"]
            case _:
                return ["bash", "-l"]

    async def release(self) -> None:
        """Container first, so that nothing is left running in the copy, then the rest.

        The socket closes whatever became of the container. The copy is taken back only
        once the container is known to be gone: one that would not go may still be
        writing in it, so the copy stays lent — and deploys held — until the agent's next
        start cleans up after it.
        """
        try:
            await self.sidecar.stop()
            removed = True
        except Exception:
            log.exception("Console %s: could not remove its operator", self.session_id)
            removed = False
        try:
            await self.control.stop()
        except Exception:
            log.warning("Console %s: could not close its socket", self.session_id, exc_info=True)
        shutil.rmtree(self.control_dir, ignore_errors=True)
        if removed:
            await self.holds.release(self.workspace.environment_id, self.session_id, self.reclaim)

    async def reclaim(self) -> None:
        if self.guard is None:
            return
        try:
            await asyncio.to_thread(self.guard.reclaim, self.remote_url)
        except Exception:
            log.exception("Console %s: the working copy of %s was not taken back",
                          self.session_id, self.workspace.environment_name)
