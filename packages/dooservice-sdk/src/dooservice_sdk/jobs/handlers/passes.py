"""The jobs that sweep a database, rehearse a pass and carry one into production."""

from __future__ import annotations

from datetime import UTC, datetime
import uuid

import msgspec

from dooservice_db_agent import EnvironmentRepository, ProjectRepository
from dooservice_models import BackupSource, BackupType
from dooservice_protocol import ConfigSweepArgs, PassApplyArgs, PassRehearseArgs

from ...configuration.catalog import ConfigCatalog
from ...configuration.sweep import ConfigSweep
from ...passes.apply import Application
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


class PassApplyJob:
    """A signed pass, carried into an environment that matters.

    The copy comes first and it is not optional: everything after it can be undone step by
    step, and the one case that cannot — a create in a model that will not archive — is
    exactly the case where somebody needs a file to restore from.
    """

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, PassApplyArgs)
        backup_id = ""
        if args.backup:
            await ctx.progress("copying the database first", 5)
            backup_id = await self.copy(ctx, args.environment_id)
        await ctx.progress("checking nothing moved", 20)
        report = await Application(ctx.sdk.configuration).on(
            args.environment_id, args.operations, args.script, args.rehearsal, backup_id, args.force
        )
        await ctx.progress("done" if report.ok else f"stopped at {report.stage}", 100)
        return {**msgspec.to_builtins(report), "ok": report.ok, "applied_at": datetime.now(UTC).isoformat()}

    @staticmethod
    async def copy(ctx: JobContext, environment_id: str) -> str:
        environment = await EnvironmentRepository.get(uuid.UUID(environment_id))
        project = await ProjectRepository.get_by_id(environment.project_id)
        backup = await ctx.sdk.backups.create(
            environment,
            project.name,
            backup_type=BackupType.DATABASE,
            description="before a pass",
            source=BackupSource.PRE_DEPLOY,
        )
        return str(backup.id)
