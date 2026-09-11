"""Where a console session runs, and what it takes to set it up and take it down.

A shell in the environment's own container needs nothing set up, and must be hung up by
hand on the way out. A session in an operator needs its container, its socket and the
working copy lent to it first — and all of it given back after, in that order, whatever
happened in between.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import shutil

from dooservice_docker import DockerClient
from dooservice_protocol import ConsoleTool

from ..git import WorkingCopyGuard
from .control import ControlServer
from .holds import EnvironmentHolds
from .sidecar import OperatorSidecar, OperatorWorkspace

log = logging.getLogger(__name__)


class EnvironmentTarget:
    """A shell inside the environment's running Odoo container."""

    def __init__(self, docker: DockerClient, session_id: str, container_id: str) -> None:
        self.docker = docker
        self.session_id = session_id
        self.container_id = container_id

    @property
    def pid_file(self) -> str:
        return f"/tmp/dooservice-console-{self.session_id}.pid"

    async def prepare(self) -> str:
        return self.container_id

    def command(self) -> list[str]:
        """The shell, started so that it can be found again to be stopped.

        Docker has no call that ends an exec, and closing the connection does not end
        the process: a shell left behind by every closed tab would pile up inside the
        environment's container. It records its own pid on the way in, which becomes
        the process group the session hangs up on its way out.
        """
        return [
            "sh", "-c",
            f"echo $$ > {self.pid_file}; command -v bash >/dev/null && exec bash -l; exec sh -l",
        ]

    async def hang_up(self) -> None:
        await self.docker.run_command(self.container_id, [
            "sh", "-c", f"kill -HUP -- -$(cat {self.pid_file}) 2>/dev/null; rm -f {self.pid_file}",
        ])

    async def release(self) -> None:
        """Nothing was set up for it."""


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
        if self.guard is not None:
            await self.holds.acquire(
                self.workspace.environment_id, self.session_id, lambda: asyncio.to_thread(self.guard.lend),
            )
        await self.control.start()
        return await self.sidecar.start(self.workspace, self.remote_url)

    def command(self) -> list[str]:
        match self.tool:
            case ConsoleTool.CLAUDE:
                return ["claude"]
            case ConsoleTool.OPENCODE:
                return ["opencode"]
            case _:
                return ["bash", "-l"]

    async def hang_up(self) -> None:
        """Nothing to find: the whole container goes with the session."""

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
