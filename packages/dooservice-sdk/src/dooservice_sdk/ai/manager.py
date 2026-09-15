"""The AI cases this agent is answering.

A turn is accepted at once and answered in the background, as consoles are: preparing the
database user and starting the runner can take longer than the orchestrator waits for a
reply. Only one turn per case runs at a time, and only a few per server, since each holds
a container and a database connection until it is done.

Revealing is answered here, not by the runner: the placeholder table is in the case
directory whether a runner is running or not, and a browser reading a case from last week
still needs the names back.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import re

from dooservice_transport import subjects
import msgspec
from nats.aio.client import Client as NatsClient
from nats.aio.msg import Msg

from dooservice_docker import DockerClient
from dooservice_models.constants import CASE_MAX_TURNS, CASE_TURN_FILE
from dooservice_protocol import AiCaseTurnArgs, RevealRequest, RevealResponse

from ..console.sidecar import OperatorSidecar
from ..errors import CaseBusyError, CaseLimitReachedError, CaseNotAllowedError
from .directory import CaseDirectory
from .profile import ProfileDiscovery
from .readonly import ReadOnlyRole
from .turn import LABEL_CASE, CaseTurn
from .workspace import CaseWorkspace

log = logging.getLogger(__name__)

CAPABILITY = "ai-case/1"
CASE_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")


class CaseManager:
    def __init__(
        self,
        agent_id:  str,
        nc:        NatsClient,
        docker:    DockerClient,
        cases_dir: Path,
        readonly:  ReadOnlyRole,
    ) -> None:
        self.agent_id  = agent_id
        self.nc        = nc
        self.docker    = docker
        self.cases_dir = cases_dir
        self.readonly  = readonly
        self.turns: dict[str, asyncio.Task] = {}
        self.running: dict[str, CaseTurn] = {}

    def capabilities(self) -> list[str]:
        return [CAPABILITY]

    def directory(self, case_id: str) -> CaseDirectory:
        if not CASE_ID.match(case_id):
            raise CaseNotAllowedError("the case id is not one this agent accepts")
        return CaseDirectory(self.cases_dir / case_id)

    async def listen(self) -> None:
        for subject in subjects.case_agent_inputs(self.agent_id):
            await self.nc.subscribe(subject, cb=self.on_reveal)

    async def turn(self, args: AiCaseTurnArgs, workspace: CaseWorkspace) -> dict:
        directory = self.directory(args.case_id)
        if args.case_id in self.turns:
            raise CaseBusyError(args.case_id)
        if len(self.turns) >= CASE_MAX_TURNS:
            raise CaseLimitReachedError(CASE_MAX_TURNS)
        turn = CaseTurn(self.agent_id, self.nc, self.docker, self.readonly, directory, workspace, args)
        task = asyncio.create_task(turn.run())
        self.turns[args.case_id] = task
        self.running[args.case_id] = turn
        task.add_done_callback(lambda _: self.forget(args.case_id))
        return {"accepted": True}

    async def discover_profile(self, workspace: CaseWorkspace) -> dict:
        return await ProfileDiscovery(self.docker, self.readonly, workspace).discover()

    def forget(self, case_id: str) -> None:
        self.turns.pop(case_id, None)
        self.running.pop(case_id, None)

    async def stop(self, case_id: str, reason: str) -> dict:
        task = self.turns.get(case_id)
        if task is None:
            return {"stopped": False}
        self.running[case_id].stop_reason = reason
        task.cancel()
        return {"stopped": True}

    async def on_reveal(self, message: Msg) -> None:
        try:
            _, agent_id, case_id, _ = message.subject.split(".")
            if agent_id != self.agent_id:
                return
            request = msgspec.json.decode(message.data, type=RevealRequest)
            texts = self.directory(case_id).reveal(request.texts)
            await message.respond(msgspec.json.encode(RevealResponse(texts=texts)))
        except Exception:
            log.exception("Could not reveal for %s", message.subject)

    async def shutdown(self) -> None:
        for case_id in list(self.turns):
            await self.stop(case_id, "agent_stopped")
        if self.turns:
            await asyncio.gather(*self.turns.values(), return_exceptions=True)

    async def recover(self) -> None:
        """Remove runners an earlier run of the agent left behind. Their cases stay."""
        for container_id, labels in await self.docker.find_containers(LABEL_CASE):
            case_id = labels.get(LABEL_CASE, "")
            log.warning("Removing case runner %s left by an earlier run", case_id)
            await self.docker.remove_container(container_id, force=True)
            await OperatorSidecar.remove_network(self.docker, f"case-{case_id}")
        for leftover in self.cases_dir.glob(f"*/{CASE_TURN_FILE}"):
            leftover.unlink(missing_ok=True)
