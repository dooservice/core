"""One question of one case, answered and then taken apart.

The runner does not outlive the turn. A case can sit idle for days between questions, and
a container waiting all that time would hold memory and a model's attention for nothing.

Three processes and one rule about who may do what. The runner talks to the provider and
asks for tools; it has no database, no Docker socket and no Odoo. The bridge has the ORM
and only read verbs. The agent sits between them: it turns a tool into a verb, masks what
comes back before the runner ever sees it, and publishes what happened.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import uuid

import msgspec

from dooservice_docker import DockerClient
from dooservice_models import (
    CASE_RUNNER_IMAGE,
    CASE_RUNNER_MEMORY_LIMIT,
    CASE_RUNNER_NANO_CPUS,
    CASE_RUNNER_PIDS_LIMIT,
    CASE_RUNNER_TMPFS,
    CASE_TURN_MAX_SECONDS,
    DOOSERVICE_NETWORK_NAME,
    LABEL_MANAGED,
)
from dooservice_protocol import AiCaseTurnArgs, CaseEvent, CaseEventType, ToolAnswer, ToolRequest

from ..bridge import BridgeMode, BridgeSession
from ..errors import BridgeVerbFailedError
from .masking import Masker, MaskRule
from .stream import RunnerReader
from .tools import ToolCatalog

log = logging.getLogger(__name__)

CASE_LABEL = "dooservice.case"


class CaseTurn:
    """Runs one turn and reports every step, in order, to whoever is listening."""

    def __init__(
        self,
        docker: DockerClient,
        configuration,
        args: AiCaseTurnArgs,
        masking: list[MaskRule] | None = None,
        catalog: ToolCatalog | None = None,
    ) -> None:
        self.docker = docker
        self.configuration = configuration
        self.args = args
        self.masker = Masker(masking)
        self.catalog = catalog or ToolCatalog()
        self.encoder = msgspec.json.Encoder()
        self.decoder = msgspec.json.Decoder(dict)
        self.seq = 0
        self.spent_microusd = 0

    async def run(self, publish) -> dict:
        """Start a bridge, start a runner, and pump one against the other until it ends."""
        bridge = await self.configuration.opened(self.args.environment_id, BridgeMode.READ)
        try:
            return await self.converse(bridge, publish)
        finally:
            await bridge.close()

    async def converse(self, bridge: BridgeSession, publish) -> dict:
        container, stream = await self.start_runner()
        try:
            await self.write(stream, self.opening())
            return await self.pump(bridge, stream, publish)
        finally:
            with contextlib.suppress(Exception):
                await stream.close()
            await self.docker.remove_container(container, force=True)

    async def start_runner(self):
        name = f"case_{uuid.uuid4().hex[:12]}"
        container = await self.docker.run_hardened(
            image=CASE_RUNNER_IMAGE,
            name=name,
            command=["sleep", str(CASE_TURN_MAX_SECONDS)],
            user="",
            environment={"DOOSERVICE_API_KEY": self.args.api_key, "PYTHONUNBUFFERED": "1", "HOME": "/tmp"},
            volumes={},
            network=DOOSERVICE_NETWORK_NAME,
            labels={LABEL_MANAGED: "true", CASE_LABEL: self.args.case_id},
            tmpfs=dict(CASE_RUNNER_TMPFS),
            mem_limit=CASE_RUNNER_MEMORY_LIMIT,
            nano_cpus=CASE_RUNNER_NANO_CPUS,
            pids_limit=CASE_RUNNER_PIDS_LIMIT,
            working_dir="/opt/dooservice-case",
        )
        exec_id = await self.docker.create_exec(
            container, ["python3", "-m", "dooservice_case"], {"PYTHONUNBUFFERED": "1"}, tty=False
        )
        return container, await self.docker.open_exec_stream(exec_id, tty=False)

    def opening(self) -> dict:
        """Everything the runner needs, and nothing it could look up for itself.

        The rules travel as text: they are a handful of small files, the runner has no
        database to read them from, and a case that cites the version it followed has to
        be handed exactly that version.
        """
        return {
            "case_id": self.args.case_id,
            "question": self.args.question,
            "provider": self.args.provider,
            "model": self.args.model,
            "budget_microusd": self.args.budget_microusd,
            "tools": self.catalog.offered(),
            "context": msgspec.to_builtins(self.args.context),
            "rules": [msgspec.to_builtins(rule) for rule in self.args.rules],
        }

    async def pump(self, bridge: BridgeSession, stream, publish) -> dict:
        reader = RunnerReader(stream)
        while True:
            line = await asyncio.wait_for(reader.line(), CASE_TURN_MAX_SECONDS)
            message = self.decoder.decode(line)
            if message.get("evt") == "tool_call":
                await self.serve(bridge, stream, message)
                continue
            event = self.event(message)
            await publish(event)
            if event.type in (CaseEventType.AWAITING, CaseEventType.DONE, CaseEventType.ERROR):
                return {
                    "case_id": self.args.case_id,
                    "ended": str(event.type),
                    "cost_microusd": self.spent_microusd,
                }

    async def serve(self, bridge: BridgeSession, stream, message: dict) -> None:
        """One tool, turned into a verb and answered — or refused, in words."""
        request = ToolRequest(
            id=message.get("id", 0), tool=message.get("tool", ""), arguments=message.get("args") or {}
        )
        if not self.catalog.knows(request.tool):
            await self.write(stream, msgspec.to_builtins(
                ToolAnswer(id=request.id, ok=False, error=f"{request.tool} is not a tool of this case")
            ))
            return
        try:
            result = await bridge.call(self.catalog.verb(request.tool), **self.catalog.capped(request.arguments))
        except BridgeVerbFailedError as error:
            await self.write(stream, msgspec.to_builtins(ToolAnswer(id=request.id, ok=False, error=str(error))))
            return
        masked = self.masker.answer(str(request.arguments.get("model", "")), result)
        await self.write(stream, msgspec.to_builtins(ToolAnswer(id=request.id, ok=True, result=masked)))

    def event(self, message: dict) -> CaseEvent:
        self.seq += 1
        kind = CaseEventType(message.get("evt", "message"))
        if kind is CaseEventType.USAGE:
            self.spent_microusd += int(message.get("cost_microusd", 0))
        return CaseEvent(
            type=kind,
            seq=self.seq,
            text=self.masker.restore(str(message.get("text", ""))),
            tool=str(message.get("tool", "")),
            arguments=message.get("args") or {},
            refs=message.get("refs") or [],
            detail=str(message.get("detail", "")),
            input_tokens=int(message.get("input_tokens", 0)),
            output_tokens=int(message.get("output_tokens", 0)),
            cost_microusd=int(message.get("cost_microusd", 0)),
        )

    async def write(self, stream, message: dict) -> None:
        await stream.write(json.dumps(message).encode() + b"\n")
