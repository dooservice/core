"""The jobs that sweep a database and rehearse a pass."""

from __future__ import annotations

from datetime import UTC, datetime
import uuid

import msgspec

from dooservice_protocol import ConfigSweepArgs, PassRehearseArgs

from ...configuration.catalog import ConfigCatalog
from ...configuration.sweep import ConfigSweep
from ...passes.rehearse import Rehearsal
from ..context import JobContext


class ConfigSweepJob:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, ConfigSweepArgs)
        environment = await ctx.sdk.environments.get(uuid.UUID(args.environment_id))
        catalog = ConfigCatalog.for_version(environment.odoo_version)
        report = await ConfigSweep(ctx.sdk.docker, catalog).since(environment.config.pg_db_name, args.since)
        return msgspec.to_builtins(report)


class PassRehearseJob:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, PassRehearseArgs)
        await ctx.progress("applying", 10)
        report = await Rehearsal(ctx.sdk.configuration).on(args.environment_id, args.operations, args.script)
        await ctx.progress("done" if report.ok else "failed", 100)
        return {**msgspec.to_builtins(report), "ok": report.ok, "rehearsed_at": datetime.now(UTC).isoformat()}
