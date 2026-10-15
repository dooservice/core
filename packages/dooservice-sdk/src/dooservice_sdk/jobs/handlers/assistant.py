"""The assistant of a project's Odoo: its key written where `dooservice_brain` reads it."""

from __future__ import annotations

import msgspec

from dooservice_protocol import AssistantConfigureArgs

from ...assistant import AssistantConfiguration
from ...brain import BrainService
from ...sealing import Sealing
from ..context import JobContext


class AssistantConfigure:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, AssistantConfigureArgs)
        environment = await BrainService.production(args.project_name)
        key = Sealing(ctx.sdk.config.data_dir).open(args.sealed_key)
        configuration = AssistantConfiguration(ctx.sdk.environments, ctx.sdk.config.projects_dir)
        return await configuration.write(args.project_name, environment, key, args.url, args.apply_now)
