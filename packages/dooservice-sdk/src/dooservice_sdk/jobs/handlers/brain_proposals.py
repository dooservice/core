"""The brain's proposals: the AI proposing what to improve with the account the job brought,
and a consultant's decision on one of them."""

from __future__ import annotations

import msgspec

from dooservice_protocol import BrainProposalArgs, BrainProposeArgs

from ...brain import BrainProposing, BrainService
from ...sealing import Sealing
from ..context import JobContext


class BrainPropose:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, BrainProposeArgs)
        return await BrainProposing(ctx.sdk.config.projects_dir, Sealing(ctx.sdk.config.data_dir)).run(args)


class BrainProposal:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, BrainProposalArgs)
        return BrainService(ctx.sdk.docker, ctx.sdk.config.projects_dir).proposal(args)
