"""One ORM operation in an environment's Odoo, through `odoo shell` in its own container.

The request and the program travel in environment variables, so nothing asked becomes
Python source, and the program is one of the fixed ones in `constants`. Every operation but
a committed `call` is rolled back. One shell runs at a time per environment: each loads a
whole Odoo, and the server's memory is shared by every environment on it.
"""

from __future__ import annotations

import asyncio
import json
from typing import ClassVar, Protocol

import msgspec

from dooservice_models import Environment
from dooservice_models.container import ExecResult
from dooservice_protocol import EnvironmentMode, OdooOperation, OdooQueryArgs

from ..environments.constants import ODOO_CONFIG_FILE
from ..errors import OdooAnswerTooLargeError, OdooQueryFailedError, ProductionReadOnlyError
from .constants import LOG_TAIL, MARK, MAX_ANSWER_BYTES, MAX_REASON, MAX_ROWS, PROGRAMS, SCRIPT, TIMEOUT_SECONDS


class Containers(Protocol):
    async def run_command(
        self, container_id: str, command: list[str], environment: dict[str, str] | None = None
    ) -> ExecResult: ...


class OdooShell:
    #: One lock per environment, shared by every shell of this agent.
    locks: ClassVar[dict[str, asyncio.Lock]] = {}

    def __init__(self, docker: Containers) -> None:
        self.docker = docker

    async def run(self, environment: Environment, query: OdooQueryArgs) -> dict:
        """The operation's answer; a call that changes production is refused before Odoo starts."""
        writes = query.operation is OdooOperation.CALL
        if writes and environment.mode is EnvironmentMode.PRODUCTION:
            raise ProductionReadOnlyError()
        request = msgspec.to_builtins(query) | {
            "limit": max(1, min(query.limit, MAX_ROWS)),
            "commit": writes and query.commit,
        }
        variables = {
            "DOOSERVICE_SCRIPT": SCRIPT,
            "DOOSERVICE_PROGRAM": PROGRAMS[query.operation],
            "DOOSERVICE_REQUEST": json.dumps(request),
        }
        command = [
            "timeout",
            str(TIMEOUT_SECONDS),
            "sh",
            "-c",
            f'printf "%s" "$DOOSERVICE_SCRIPT" | odoo shell -c {ODOO_CONFIG_FILE} --no-http --log-level=warn',
        ]
        lock = self.locks.setdefault(str(environment.id), asyncio.Lock())
        async with lock:
            finished = await self.docker.run_command(environment.container(), command, variables)
        return self.answer(finished.output)

    @staticmethod
    def answer(output: str) -> dict:
        for line in output.splitlines():
            if not line.startswith(MARK):
                continue
            if len(line) > MAX_ANSWER_BYTES:
                raise OdooAnswerTooLargeError(len(line))
            told = json.loads(line[len(MARK) :])
            if not told.get("ok"):
                raise OdooQueryFailedError(str(told.get("error", ""))[:MAX_REASON])
            return told.get("answer", {})
        tail = " ".join(output.strip().splitlines()[-LOG_TAIL:])
        raise OdooQueryFailedError(tail[-MAX_REASON:] or "Odoo stopped before answering")
