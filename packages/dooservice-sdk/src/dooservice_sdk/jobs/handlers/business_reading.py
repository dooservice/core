"""The reading of a project's production: no AI, nothing spent, the facts stay on this server.

Also what every business job builds from its context."""

from __future__ import annotations

import msgspec

from dooservice_protocol import ReadingArgs

from ...business import BusinessService
from ...business.bridges import EnvironmentBridges
from ...sealing import Sealing
from ..context import JobContext


class BusinessJobs:
    """What every business job builds from its context: the service, the sealing, the bridges."""

    @staticmethod
    def service(ctx: JobContext) -> BusinessService:
        return BusinessService(ctx.sdk.docker, ctx.sdk.config.projects_dir)

    @staticmethod
    def sealing(ctx: JobContext) -> Sealing:
        return Sealing(ctx.sdk.config.data_dir)

    @staticmethod
    def bridges(ctx: JobContext) -> EnvironmentBridges:
        config = ctx.sdk.config
        return EnvironmentBridges(ctx.sdk.docker, ctx.sdk.pins, config.projects_dir, config.data_dir)


class BusinessRead:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, ReadingArgs)
        service = BusinessJobs.service(ctx)
        environment, project = await service.located(args.environment)
        return msgspec.to_builtins(await service.refresh(project, environment, args.reason))
