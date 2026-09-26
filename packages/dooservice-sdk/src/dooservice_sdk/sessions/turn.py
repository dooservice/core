"""One turn of a session: start a runner, start a bridge, and pump one against the other.

Three processes and one rule about who may do what. The runner talks to the model and asks
for tools; it has no database, no Docker socket and no Odoo. The bridge has the ORM and,
in this mode, only the verbs that read. The agent sits between them, turning a tool into a
verb and masking what comes back before the runner ever sees it.

Nothing here writes to Odoo. What a turn produces is a proposal — words and a list of
actions — and the actions are carried out later, by somebody pressing a button.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from pathlib import Path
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

from ..bridge import BridgeSession, FrameReader
from . import tools
from .bridge_open import open_for_reading

log = logging.getLogger(__name__)

SESSION_LABEL = "sh.dooservice.session"


class Account(msgspec.Struct):
    """The organization's own account with a provider, for the length of one turn.

    It travels with the job: no server keeps a key, and the container that talks to the
    provider gets it as an environment variable that dies with the turn.
    """

    provider: str = "anthropic"
    api_key:  str = ""
    model:    str = ""


class Outcome(msgspec.Struct):
    """What a turn ended with. Exactly one of the three is filled in."""

    proposal: dict | None = None
    plan:     list[str] = msgspec.field(default_factory=list)
    refused:  str = ""
    error:    str = ""
    spent:    float = 0.0


class Turn:
    def __init__(self, docker: DockerClient, projects_dir: Path, account: Account) -> None:
        self.docker = docker
        self.projects_dir = projects_dir
        self.account = account
        self.decoder = msgspec.json.Decoder(dict)
        self.spent_microusd = 0

    async def run(self, environment_id: str, opening: dict, closing: tuple[tools.Tool, ...]) -> Outcome:
        bridge = await open_for_reading(self.docker, self.projects_dir, environment_id)
        try:
            return await self.converse(bridge, {**opening, "tools": tools.offered(closing)})
        finally:
            await bridge.close()

    async def converse(self, bridge: BridgeSession, opening: dict) -> Outcome:
        container, stream = await self.start_runner()
        try:
            await stream.write(msgspec.json.encode(self.completed(opening)) + b"\n")
            return await self.pump(bridge, stream)
        finally:
            with contextlib.suppress(Exception):
                await stream.close()
            await self.docker.remove_container(container, force=True)

    def completed(self, opening: dict) -> dict:
        return {
            "mode": "session",
            "provider": self.account.provider,
            "api_key": self.account.api_key,
            "model": self.account.model,
            **opening,
        }

    async def start_runner(self):
        """A container with the model's process inside, holding nothing it could leak.

        No volumes, no Docker socket, memory and processes capped, and a lifetime after
        which it goes away whether or not anybody came back for it.
        """
        name = f"session_{uuid.uuid4().hex[:12]}"
        container = await self.docker.run_hardened(
            image=CASE_RUNNER_IMAGE,
            name=name,
            command=["sleep", str(CASE_TURN_MAX_SECONDS)],
            user="",
            environment={"DOOSERVICE_API_KEY": self.account.api_key, "PYTHONUNBUFFERED": "1", "HOME": "/tmp"},
            volumes={},
            network=DOOSERVICE_NETWORK_NAME,
            labels={LABEL_MANAGED: "true", SESSION_LABEL: name},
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

    async def pump(self, bridge: BridgeSession, stream) -> Outcome:
        """Read what the runner says until it ends, serving every tool it asks for."""
        reader = FrameReader(stream)
        while True:
            try:
                line = await asyncio.wait_for(reader.line(), CASE_TURN_MAX_SECONDS)
            except TimeoutError:
                return Outcome(error="the model took too long to answer", spent=self.spent())
            except EOFError:
                return Outcome(error="the runner closed without an answer", spent=self.spent())
            if not line:
                return Outcome(error="the runner closed without an answer", spent=self.spent())

            message = self.decoder.decode(line)
            match message.get("evt"):
                case "tool_call":
                    await self.serve(bridge, stream, message)
                case "usage":
                    self.spent_microusd += int(message.get("cost_microusd", 0))
                case "proposal":
                    return Outcome(proposal=message.get("proposal", {}), spent=self.spent())
                case "plan":
                    return Outcome(plan=list(message.get("tasks", [])), spent=self.spent())
                case "refused":
                    return Outcome(refused=str(message.get("reason", "")), spent=self.spent())
                case "error":
                    return Outcome(error=str(message.get("detail", "")), spent=self.spent())

    async def serve(self, bridge: BridgeSession, stream, message: dict) -> None:
        """One tool, asked of the bridge and handed straight back.

        A verb that fails is an answer too: the model asked for a model that does not
        exist or a field that is not there, and being told so is how it corrects itself.
        """
        name = str(message.get("tool", ""))
        verb = tools.verb_of(name)
        if not verb:
            await self.answer(stream, message, ok=False, error=f"{name} is not a tool of this session")
            return
        try:
            result = await bridge.call(verb, **tools.capped(dict(message.get("args", {}))))
        except Exception as error:
            await self.answer(stream, message, ok=False, error=str(error))
            return
        await self.answer(stream, message, ok=True, result=result)

    @staticmethod
    async def answer(stream, message: dict, *, ok: bool, result=None, error: str = "") -> None:
        reply = {"id": message.get("id"), "ok": ok, "result": result, "error": error}
        await stream.write(msgspec.json.encode(reply) + b"\n")

    def spent(self) -> float:
        """In dollars, which is the unit anybody reading a session cares about."""
        return round(self.spent_microusd / 1_000_000, 6)
