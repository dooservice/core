"""Asking the runner for the test script of a pass.

The same container as a turn and the same rule about who talks to a provider, but a much
shorter conversation: one question, one answer, no tools. What comes back is either a
script the platform can run or an error, because a draft nobody can run is worse than no
draft at all.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import uuid

import msgspec

from dooservice_models import (
    CASE_RUNNER_IMAGE,
    CASE_RUNNER_MEMORY_LIMIT,
    CASE_RUNNER_NANO_CPUS,
    CASE_RUNNER_PIDS_LIMIT,
    CASE_RUNNER_TMPFS,
    DOOSERVICE_NETWORK_NAME,
    LABEL_MANAGED,
)
from dooservice_protocol import ScriptDraftArgs

from .stream import RunnerReader

DRAFT_MAX_SECONDS = 180


class ScriptDraft:
    def __init__(self, docker) -> None:
        self.docker = docker
        self.decoder = msgspec.json.Decoder(dict)

    async def of(self, args: ScriptDraftArgs) -> dict:
        container, stream = await self.start(args)
        try:
            await stream.write(json.dumps(self.opening(args)).encode() + b"\n")
            return await self.read(stream)
        finally:
            with contextlib.suppress(Exception):
                await stream.close()
            await self.docker.remove_container(container, force=True)

    @staticmethod
    def opening(args: ScriptDraftArgs) -> dict:
        return {
            "mode": "draft",
            "provider": args.provider,
            "model": args.model,
            "criteria": args.criteria,
            "operations": args.operations,
        }

    async def start(self, args: ScriptDraftArgs):
        name = f"draft_{uuid.uuid4().hex[:12]}"
        container = await self.docker.run_hardened(
            image=CASE_RUNNER_IMAGE,
            name=name,
            command=["sleep", str(DRAFT_MAX_SECONDS)],
            user="",
            environment={"DOOSERVICE_API_KEY": args.api_key, "PYTHONUNBUFFERED": "1", "HOME": "/tmp"},
            volumes={},
            network=DOOSERVICE_NETWORK_NAME,
            labels={LABEL_MANAGED: "true"},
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

    async def read(self, stream) -> dict:
        reader = RunnerReader(stream)
        cost = 0
        while True:
            message = self.decoder.decode(await asyncio.wait_for(reader.line(), DRAFT_MAX_SECONDS))
            match message.get("evt"):
                case "usage":
                    cost += int(message.get("cost_microusd", 0))
                case "script":
                    return {"script": message.get("script", {}), "cost_microusd": cost, "ok": True}
                case "error":
                    return {"script": {}, "cost_microusd": cost, "ok": False, "detail": message.get("detail", "")}
                case "done":
                    return {"script": {}, "cost_microusd": cost, "ok": False, "detail": "no script came back"}
