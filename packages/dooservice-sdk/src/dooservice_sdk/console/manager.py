"""The terminal sessions this agent is carrying.

Opening is answered before the session is ready, on purpose. The request arrives as a
query the orchestrator waits on, and starting a process can take longer than it is
willing to wait — so the session is accepted, subscribed and handed to a task, and
readiness is announced on the session's own subjects where the browser is listening.
"""

from __future__ import annotations

import asyncio
import logging

from nats.aio.client import Client as NatsClient

from dooservice_docker import DockerClient
from dooservice_models.constants import CONSOLE_MAX_SESSIONS
from dooservice_protocol import ConsoleOpenArgs

from ..errors import ConsoleLimitReachedError
from .session import ConsoleSession, EndReason

log = logging.getLogger(__name__)

CAPABILITY = "console/1"


class ConsoleManager:
    def __init__(self, agent_id: str, nc: NatsClient, docker: DockerClient) -> None:
        self.agent_id = agent_id
        self.nc       = nc
        self.docker   = docker
        self.sessions: dict[str, ConsoleSession] = {}
        self.running:  set[asyncio.Task] = set()

    async def open(self, args: ConsoleOpenArgs, container_id: str) -> dict:
        """Accept a session and start it in the background.

        Asking again for a session that is already open is not an error: the first
        request may have succeeded after the orchestrator stopped waiting for it.
        """
        if args.session_id in self.sessions:
            return {"accepted": True}
        if len(self.sessions) >= CONSOLE_MAX_SESSIONS:
            raise ConsoleLimitReachedError(CONSOLE_MAX_SESSIONS)

        session = ConsoleSession(
            session_id=args.session_id,
            agent_id=self.agent_id,
            nc=self.nc,
            docker=self.docker,
            container_id=container_id,
            tool=args.tool,
            cols=args.cols,
            rows=args.rows,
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

    async def shutdown(self) -> None:
        for session in list(self.sessions.values()):
            session.finish(EndReason.STOPPED)
        if self.running:
            await asyncio.gather(*self.running, return_exceptions=True)
