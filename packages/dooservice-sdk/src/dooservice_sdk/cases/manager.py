"""The agent's side of cases: run a turn and say out loud what happened.

Every event is published twice over, in a manner of speaking: once on the case's own NATS
subject, which is what a browser follows live, and once in what the job answers, which is
what the orchestrator writes into the thread. Somebody who arrives late reads the same
story as somebody who watched it.
"""

from __future__ import annotations

import logging

import msgspec

from dooservice_models import CASE_EVENT_SUBJECT
from dooservice_protocol import AiCaseTurnArgs, CaseEvent

from .masking import MaskRule
from .turn import CaseTurn

log = logging.getLogger(__name__)


class CaseManager:
    def __init__(self, agent_id: str, nc, docker, configuration) -> None:
        self.agent_id = agent_id
        self.nc = nc
        self.docker = docker
        self.configuration = configuration
        self.encoder = msgspec.json.Encoder()

    async def turn(self, args: AiCaseTurnArgs, masking: list[MaskRule] | None = None) -> dict:
        events: list[dict] = []

        async def publish(event: CaseEvent) -> None:
            events.append(msgspec.to_builtins(event))
            await self.announce(args.case_id, event)

        answer = await CaseTurn(self.docker, self.configuration, args, masking).run(publish)
        return {**answer, "events": events}

    async def announce(self, case_id: str, event: CaseEvent) -> None:
        """A browser that is not listening is not a failure: the thread keeps everything."""
        try:
            await self.nc.publish(CASE_EVENT_SUBJECT.format(case_id=case_id), self.encoder.encode(event))
        except Exception:
            log.warning("could not publish an event of case %s", case_id, exc_info=True)
