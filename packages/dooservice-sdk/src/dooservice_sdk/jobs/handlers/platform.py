"""What the panel asks of this server about its platform."""

from __future__ import annotations

from uuid import UUID

from dooservice_transport.protocol.update_schedule import UpdateSchedule
import msgspec

from dooservice_db_agent import EnvironmentRepository
from dooservice_protocol import AgentSettingsArgs, EnvRenewImageArgs

from ...errors import UnknownTimezoneError
from ...platform.early import EarlyUpdates
from ...platform.schedule import ScheduleFile, UpdateClock
from ..context import JobContext


class AgentSettings:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, AgentSettingsArgs)
        data_dir = ctx.sdk.config.data_dir
        EarlyUpdates(data_dir).set(args.early_updates)
        if args.schedule is not None:
            schedule = msgspec.convert(args.schedule, UpdateSchedule)
            if not UpdateClock.known(schedule.timezone):
                raise UnknownTimezoneError(schedule.timezone)
            ScheduleFile(data_dir).write(schedule)
        return {"early_updates": args.early_updates, "schedule": msgspec.to_builtins(ScheduleFile(data_dir).read())}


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
            container = await images.environments.live_container(environment)
            revision = ctx.sdk.docker.tag_of(await ctx.sdk.docker.image_name_of(container)) if container else ""
        return {"environment_id": args.environment_id, "renewed": renewed, "revision": revision}
