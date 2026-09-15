"""One question in a case, answered by a runner started for it and removed after.

The runner does not outlive the turn. A case can sit idle for days between questions, and
a container waiting all that time would hold memory and a database connection for nothing.
What it needs to carry on — the conversation so far, the placeholders — is in the case
directory, and the key comes back with the next question.

The runner writes each step as a line of JSON on its output. The agent numbers the lines
and publishes them; anything that is not an event, such as a traceback, stays in this
agent's log and goes nowhere else.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging

from dooservice_transport import subjects
import msgspec
from nats.aio.client import Client as NatsClient

from dooservice_docker import DockerClient
from dooservice_models.constants import (
    CASE_DIR,
    CASE_MEMORY_LIMIT,
    CASE_NANO_CPUS,
    CASE_PIDS_LIMIT,
    CASE_RUNNER_IMAGE,
    CASE_TMPFS,
    CASE_TURN_MAX_SECONDS,
    OPERATOR_USER,
    PGDOG_CONTAINER_NAME,
)
from dooservice_protocol import AiCaseTurnArgs, CaseEvent, CaseEventType

from ..console.sidecar import OperatorSidecar
from .directory import CaseDirectory
from .readonly import ReadOnlyRole
from .workspace import CaseWorkspace

log = logging.getLogger(__name__)

LABEL_CASE = "dooservice.case"
LOG_TAIL_EVERYTHING = 1_000_000
TERMINAL_EVENTS = {CaseEventType.AWAITING, CaseEventType.STOPPED, CaseEventType.ERROR}


class CaseTurn:
    def __init__(
        self,
        agent_id: str,
        nc: NatsClient,
        docker: DockerClient,
        readonly: ReadOnlyRole,
        directory: CaseDirectory,
        workspace: CaseWorkspace,
        args: AiCaseTurnArgs,
    ) -> None:
        self.agent_id = agent_id
        self.nc = nc
        self.docker = docker
        self.readonly = readonly
        self.directory = directory
        self.workspace = workspace
        self.args = args
        self.container_id: str | None = None
        self.network_created = False
        self.finished = False
        self.stop_reason = ""

    @property
    def name(self) -> str:
        return f"case_{self.args.case_id}"

    @property
    def network(self) -> str:
        return f"case-{self.args.case_id}"

    async def run(self) -> None:
        self.directory.create()
        await self.publish(CaseEvent(type=CaseEventType.STARTED, seq=0))
        try:
            await asyncio.wait_for(self.answer(), timeout=CASE_TURN_MAX_SECONDS)
        except asyncio.CancelledError:
            await self.publish(CaseEvent(type=CaseEventType.STOPPED, seq=0, reason=self.stop_reason or "stopped"))
            raise
        except TimeoutError:
            await self.publish(CaseEvent(type=CaseEventType.STOPPED, seq=0, reason="too_long"))
        except Exception as error:
            log.exception("Case %s failed", self.args.case_id)
            await self.publish(CaseEvent(type=CaseEventType.ERROR, seq=0, text=str(error)))
        finally:
            await self.release()

    async def answer(self) -> None:
        reader = await self.readonly.ensure(
            self.workspace.database, self.workspace.owner, self.workspace.owner_password,
        )
        if not await self.docker.image_present(CASE_RUNNER_IMAGE):
            await self.docker.pull_image(CASE_RUNNER_IMAGE)
        self.directory.hand_over({
            "text": self.args.text,
            "api_key": self.args.api_key,
            "provider": self.args.provider.value,
            "model": self.args.model,
            "price": msgspec.to_builtins(self.args.price),
            "budget_microusd": self.args.budget_microusd,
            "masking": msgspec.to_builtins(self.args.masking),
            "language": self.args.language,
            "agent": self.args.agent.value,
            "profile": self.args.profile,
        })
        await self.docker.create_network(self.network, {LABEL_CASE: self.args.case_id})
        self.network_created = True
        await self.docker.connect_container(self.network, PGDOG_CONTAINER_NAME)
        self.container_id = await self.docker.run_hardened(
            CASE_RUNNER_IMAGE,
            self.name,
            user=OPERATOR_USER,
            environment=self.workspace.environment(reader),
            volumes={str(self.directory.path): {"bind": CASE_DIR, "mode": "rw"}},
            network=self.network,
            labels={LABEL_CASE: self.args.case_id},
            tmpfs=dict(CASE_TMPFS),
            mem_limit=CASE_MEMORY_LIMIT,
            nano_cpus=CASE_NANO_CPUS,
            pids_limit=CASE_PIDS_LIMIT,
            working_dir=CASE_DIR,
        )
        await self.relay(self.container_id)
        exit_code = await self.docker.wait_container(self.container_id)
        if not self.finished:
            await self.publish(CaseEvent(
                type=CaseEventType.ERROR, seq=0, text=f"the runner stopped without answering (exit {exit_code})",
            ))

    async def relay(self, container_id: str) -> None:
        stream = await self.docker.open_log_stream(container_id, LOG_TAIL_EVERYTHING, True)
        try:
            async for line in stream.lines():
                await self.relay_line(line)
        finally:
            await stream.close()

    async def relay_line(self, line: str) -> None:
        if not line.startswith("{"):
            log.info("case %s runner: %s", self.args.case_id, line)
            return
        try:
            fields = msgspec.json.decode(line)
            fields["seq"] = 0
            event = msgspec.convert(fields, CaseEvent)
        except (msgspec.DecodeError, msgspec.ValidationError, TypeError):
            log.warning("case %s runner wrote a line that is not an event", self.args.case_id)
            return
        await self.publish(event)

    async def publish(self, event: CaseEvent) -> None:
        event.seq = self.directory.next_seq()
        if event.type in TERMINAL_EVENTS:
            self.finished = True
        await self.nc.publish(subjects.case_evt(self.agent_id, self.args.case_id), msgspec.json.encode(event))

    async def release(self) -> None:
        self.directory.take_back()
        if self.container_id is not None:
            with contextlib.suppress(Exception):
                await self.docker.remove_container(self.container_id, force=True)
            self.container_id = None
        if self.network_created:
            await OperatorSidecar.remove_network(self.docker, self.network)
            self.network_created = False
