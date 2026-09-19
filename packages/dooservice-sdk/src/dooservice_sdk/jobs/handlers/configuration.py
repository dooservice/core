"""The jobs an orchestrator can ask of an environment's configuration.

Three, and none of them changes anything: photograph it, compare two photographs, run a
script against it. What comes back is what may leave the customer's server — an
identifier, a digest, a count, a list of operations described in business words — and
never the rows themselves.
"""

from __future__ import annotations

import msgspec

from dooservice_protocol import ConfigDiffArgs, ConfigSnapshotArgs, TestsRunArgs

from ..context import JobContext


class ConfigSnapshotJob:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, ConfigSnapshotArgs)
        record = await ctx.sdk.configuration.take(args.environment_id, args.purpose)
        return msgspec.to_builtins(record)


class ConfigDiffJob:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, ConfigDiffArgs)
        diff = ctx.sdk.configuration.difference(args.environment_id, args.before, args.after)
        return msgspec.to_builtins(diff)


class ScriptRunJob:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, TestsRunArgs)
        report = await ctx.sdk.configuration.check(args.environment_id, args.script)
        return msgspec.to_builtins(report)
