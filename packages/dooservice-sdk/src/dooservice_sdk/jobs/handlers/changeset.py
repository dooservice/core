"""The two ways an agent acts on a change set.

Both hold the environment the way a deploy does, so an open console or a pull never
rewrites its code while steps are being carried out on it, and both answer with the
outcome itself: the orchestrator waits for it rather than hearing back later.
"""

from __future__ import annotations

import msgspec

from dooservice_protocol import AiChangeSetApplyArgs, AiChangeSetRehearseArgs

from ..context import JobContext


class ChangeSetRehearse:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, AiChangeSetRehearseArgs)
        async with ctx.changing_code(args.environment_id):
            return await ctx.sdk.changesets.rehearse(
                args.environment_id, [msgspec.to_builtins(step) for step in args.steps], args.checks,
            )


class ChangeSetApply:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, AiChangeSetApplyArgs)
        async with ctx.changing_code(args.environment_id):
            return await ctx.sdk.changesets.apply(
                args.environment_id, [msgspec.to_builtins(step) for step in args.steps], args.rehearsal,
            )
