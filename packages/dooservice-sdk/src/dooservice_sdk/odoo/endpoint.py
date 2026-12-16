"""An operation the orchestrator signed, carried to `dooservice_connect` inside the Odoo container.

The agent neither reads nor builds the operation: Odoo checks the signature and runs it as
the user it names.
"""

from __future__ import annotations

import json
from typing import Protocol

from dooservice_models import Environment
from dooservice_models.container import ExecResult
from dooservice_protocol import OdooReply

from ..errors import OdooAnswerTooLargeError, OdooModuleMissingError, OdooQueryFailedError
from .constants import MAX_ANSWER_BYTES, MAX_REASON, MISSING_STATUS, QUERY_COMMAND


class Containers(Protocol):
    async def run_command(
        self, container_id: str, command: list[str], environment: dict[str, str] | None = None
    ) -> ExecResult: ...


class OdooEndpoint:
    def __init__(self, docker: Containers) -> None:
        self.docker = docker

    async def ask(self, environment: Environment, token: str) -> OdooReply:
        finished = await self.docker.run_command(environment.container(), QUERY_COMMAND, {"DOOSERVICE_TOKEN": token})
        body, _, status = finished.output.rstrip().rpartition("\n")
        if status == MISSING_STATUS:
            raise OdooModuleMissingError()
        if len(body) > MAX_ANSWER_BYTES:
            raise OdooAnswerTooLargeError(len(body))
        try:
            told = json.loads(body)
        except ValueError as error:
            raise OdooQueryFailedError(f"HTTP {status}: {body[-MAX_REASON:]}") from error
        return OdooReply(
            ok=bool(told.get("ok")),
            answer=told.get("answer") or {},
            code=str(told.get("code") or ""),
            error=str(told.get("error") or "")[:MAX_REASON],
        )
