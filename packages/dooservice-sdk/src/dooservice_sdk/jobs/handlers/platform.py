"""What the panel asks of this server about its platform."""

from __future__ import annotations

from uuid import UUID

import msgspec

from dooservice_db_agent import EnvironmentRepository
from dooservice_protocol import AgentSettingsArgs, EnvRenewImageArgs

from ...platform.early import EarlyUpdates
from ..context import JobContext


class AgentSettings:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, AgentSettingsArgs)
        EarlyUpdates(ctx.sdk.config.data_dir).set(args.early_updates)
        return {"early_updates": args.early_updates}


class EnvRenewImage:
    """Somebody asking for the new image now: tried again even where it failed before."""

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, EnvRenewImageArgs)
        async with ctx.changing_code(args.environment_id):
            environment = await EnvironmentRepository.get(UUID(args.environment_id))
            images = ctx.sdk.environment_images
            images.pins.forgive(args.environment_id)
            await ctx.progress("Taking a backup and recreating the container", 10)
            renewed = await images.renew(environment)
        return {"environment_id": args.environment_id, "renewed": renewed}
