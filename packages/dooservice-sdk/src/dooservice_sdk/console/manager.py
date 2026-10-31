"""The terminal sessions this agent is carrying.

Opening is answered before the session is ready, on purpose. The request arrives as a
query the orchestrator waits on, and starting a process can take longer than it is
willing to wait — so the session is accepted, subscribed and handed to a task, and
readiness is announced on the session's own subjects where the browser is listening.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import shutil
from uuid import UUID

from dooservice_transport.subjects import Subjects
import msgspec

from dooservice_docker import DockerClient
from dooservice_models.constants import CONSOLE_MAX_SESSIONS, OPERATOR_CONTROL_SOCKET
from dooservice_protocol import AgentCapability, ConsoleEvent, ConsoleEventType, ConsoleOpenArgs, PublishedPullRequest

from ..code import PublishResult
from ..errors import ConsoleLimitReachedError, ConsolesUnavailableError
from .bus import ConsoleBus
from .constants import LABEL_CONSOLE_ADDONS, LABEL_CONSOLE_REMOTE, LABEL_CONSOLE_SESSION
from .control import ControlServer, Publish
from .history import ConversationHistory
from .holds import EnvironmentHolds
from .images import OperatorImages
from .production_access import ProductionAccess
from .session import ConsoleSession, EndReason
from .sidecar import OperatorSidecar, OperatorWorkspace
from .target import OperatorTarget
from .working_copy import WorkingCopyGuard

log = logging.getLogger(__name__)


class ConsoleManager:
    def __init__(
        self,
        agent_id: str,
        nc: ConsoleBus,
        docker: DockerClient,
        consoles_dir: Path | None = None,
        images: OperatorImages | None = None,
    ) -> None:
        self.agent_id = agent_id
        self.nc = nc
        self.docker = docker
        self.consoles_dir = consoles_dir
        self.images = images
        self.holds = EnvironmentHolds()
        self.sessions: dict[str, ConsoleSession] = {}
        self.running: set[asyncio.Task] = set()

    @property
    def serves_operators(self) -> bool:
        return self.consoles_dir is not None and self.images is not None

    def operator_images(self) -> OperatorImages:
        if self.images is None:
            raise ConsolesUnavailableError()
        return self.images

    def sessions_dir(self) -> Path:
        if self.consoles_dir is None:
            raise ConsolesUnavailableError()
        return self.consoles_dir

    def capabilities(self) -> list[str]:
        """`console/1`, and one `operator/{version}` for each operator image on this server."""
        if not self.serves_operators:
            return [AgentCapability.CONSOLE]
        return [AgentCapability.CONSOLE, *self.operator_images().capabilities()]

    def operator_target(
        self,
        args: ConsoleOpenArgs,
        workspace: OperatorWorkspace,
        remote_url: str | None,
        publish: Publish | None = None,
        production: ProductionAccess | None = None,
    ) -> OperatorTarget:
        control_dir = self.sessions_dir() / args.session_id
        control = ControlServer(
            control_dir / OPERATOR_CONTROL_SOCKET,
            args.session_id,
            workspace,
            self.docker,
            self.holds,
            publish,
            self.recorder(args.session_id) if workspace.stage == "production" else None,
        )
        return OperatorTarget(
            self.docker,
            args.session_id,
            args.tool,
            workspace,
            remote_url,
            control_dir,
            control,
            self.holds,
            production,
        )

    def recorder(self, session_id: str):
        """What a production session runs, sent to the orchestrator to keep."""

        async def record(text: str) -> None:
            event = ConsoleEvent(type=ConsoleEventType.COMMAND, message=text)
            await self.nc.publish(Subjects.console_evt(self.agent_id, session_id), msgspec.json.encode(event))

        return record

    async def announce(self, session_id: str, published: PublishResult) -> None:
        """What a session published, for the orchestrator to list on the environment."""
        pulls = [
            PublishedPullRequest(repository=pull.repository, url=pull.url, number=pull.number, updated=pull.updated)
            for pull in published.pull_requests
            if not pull.failure
        ]
        event = ConsoleEvent(type=ConsoleEventType.PUBLISHED, branch=published.branch, pull_requests=pulls)
        await self.nc.publish(Subjects.console_evt(self.agent_id, session_id), msgspec.json.encode(event))

    async def open(self, args: ConsoleOpenArgs, target: OperatorTarget) -> dict:
        """Accept a session and start it in the background.

        Asking again for a session that is already open is not an error: the first
        request may have succeeded after the orchestrator stopped waiting for it.
        """
        if args.session_id in self.sessions:
            return {"accepted": True}
        if len(self.sessions) >= CONSOLE_MAX_SESSIONS:
            raise ConsoleLimitReachedError(CONSOLE_MAX_SESSIONS)
        if args.tool.is_ai:
            self.holds.claim_ai(str(UUID(args.environment_id)), args.session_id)

        session = ConsoleSession(
            session_id=args.session_id,
            agent_id=self.agent_id,
            nc=self.nc,
            docker=self.docker,
            target=target,
            cols=args.cols,
            rows=args.rows,
            production=args.production,
        )
        await session.listen()
        self.sessions[args.session_id] = session
        task = asyncio.create_task(self.supervise(session))
        self.running.add(task)
        task.add_done_callback(self.running.discard)
        return {"accepted": True}

    async def supervise(self, session: ConsoleSession) -> None:
        try:
            await session.run()
        except Exception:
            log.exception("Console %s ended with an error", session.session_id)
        finally:
            self.sessions.pop(session.session_id, None)
            log.info("Console %s ended: %s", session.session_id, session.end_reason)

    async def close(self, session_id: str, reason: str) -> dict:
        session = self.sessions.get(session_id)
        if session is None:
            return {"closed": False}
        session.finish(reason)
        return {"closed": True}

    async def allow_changes(self, session_id: str, until: float) -> dict:
        """Write until when the session may change its database where its tools read it."""
        session = self.sessions.get(session_id)
        if session is None:
            return {"allowed": False}
        session.target.allow_changes(until)
        return {"allowed": until > 0}

    async def shutdown(self) -> None:
        for session in list(self.sessions.values()):
            session.finish(EndReason.STOPPED)
        if self.running:
            await asyncio.gather(*self.running, return_exceptions=True)

    async def recover(self) -> None:
        """Clean up after sessions an earlier run of the agent did not live to close.

        Their operators may still be running with a working copy lent to them. They go
        first, then their networks, then the copies are taken back — the same order a
        session closing normally follows.
        """
        lent: dict[str, str | None] = {}
        for container_id, labels in await self.docker.find_containers(LABEL_CONSOLE_SESSION):
            session_id = labels.get(LABEL_CONSOLE_SESSION, "")
            log.warning("Removing operator %s left by an earlier run", session_id)
            await self.docker.remove_container(container_id, force=True)
            await OperatorSidecar.remove_network(self.docker, f"console-{session_id}")
            if labels.get(LABEL_CONSOLE_ADDONS):
                lent[labels[LABEL_CONSOLE_ADDONS]] = labels.get(LABEL_CONSOLE_REMOTE)
        for addons_dir, remote_url in lent.items():
            if not Path(addons_dir).is_dir():
                continue
            try:
                await asyncio.to_thread(WorkingCopyGuard(Path(addons_dir)).reclaim, remote_url)
            except Exception:
                log.exception("Could not take back the working copy at %s", addons_dir)
        if self.consoles_dir is not None and self.consoles_dir.is_dir():
            for leftover in self.consoles_dir.iterdir():
                shutil.rmtree(leftover, ignore_errors=True)
        if self.consoles_dir is not None:
            await asyncio.to_thread(ConversationHistory(self.consoles_dir.parent).forget_stale)
