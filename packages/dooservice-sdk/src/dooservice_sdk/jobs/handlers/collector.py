"""The collector, asked by the orchestrator: what it still holds for this server goes along."""

from __future__ import annotations

import msgspec

from dooservice_protocol import CollectorWanted

from ...collector import Collector
from ..context import JobContext


class CollectorRun:
    async def run(self, ctx: JobContext) -> dict:
        wanted = msgspec.convert(ctx.args, CollectorWanted)
        report = await Collector(ctx.sdk, ctx.journal, ctx.job_id).run(wanted)
        return msgspec.to_builtins(report)
