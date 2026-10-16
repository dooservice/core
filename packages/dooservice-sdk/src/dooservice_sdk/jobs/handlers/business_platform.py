"""The platform's own business jobs: rehearse on the test copy, apply and undo on production,
and write the assistant's key. None of them asks a model."""

from __future__ import annotations

import msgspec

from dooservice_protocol import ApplyArgs, ConfigureArgs, RunArgs, UndoArgs

from ...business.applying import BusinessApplying
from ...business.configuration import BusinessConfiguration
from ...business.configuring import BusinessConfiguring
from ...business.rehearsal import CaseRehearsal
from ...business.restarts import PendingRestart
from ...business.test_copy import TestCopy
from ...sealing import Sealing
from ..context import JobContext
from .business_reading import BusinessJobs


class BusinessRun:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, RunArgs)
        service = BusinessJobs.service(ctx)
        environment, project = await service.located(args.environment)
        copy = TestCopy(ctx.sdk.docker, ctx.sdk.services.pg, ctx.sdk.pgdog, service.store(project))
        rehearsal = CaseRehearsal(BusinessJobs.bridges(ctx), copy)
        return msgspec.to_builtins(await rehearsal.run(args, environment, project))


class BusinessApply:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, ApplyArgs)
        applying = BusinessApplying(BusinessJobs.service(ctx), BusinessJobs.bridges(ctx), ctx.sdk.backups)
        return msgspec.to_builtins(await applying.apply(args))


class BusinessUndo:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, UndoArgs)
        applying = BusinessApplying(BusinessJobs.service(ctx), BusinessJobs.bridges(ctx), ctx.sdk.backups)
        return msgspec.to_builtins(await applying.undo(args))


class BusinessConfigure:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, ConfigureArgs)
        projects_dir = ctx.sdk.config.projects_dir
        configuring = BusinessConfiguring(
            BusinessJobs.service(ctx),
            BusinessConfiguration(ctx.sdk.environments, projects_dir),
            PendingRestart(ctx.sdk.environments, projects_dir),
            Sealing(ctx.sdk.config.data_dir),
        )
        return msgspec.to_builtins(await configuring.run(args))
