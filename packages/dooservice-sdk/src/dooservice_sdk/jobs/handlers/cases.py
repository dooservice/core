"""The job that answers one question of one case."""

from __future__ import annotations

import msgspec

from dooservice_protocol import AiCaseTurnArgs, ScriptDraftArgs

from ...cases.draft import ScriptDraft
from ...cases.masking import MaskRule
from ..context import JobContext


class CaseTurnJob:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, AiCaseTurnArgs)
        masking = msgspec.convert(ctx.args.get("masking", []), list[MaskRule])
        return await ctx.cases.turn(args, masking)


class ScriptDraftJob:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, ScriptDraftArgs)
        return await ScriptDraft(ctx.sdk.docker).of(args)
