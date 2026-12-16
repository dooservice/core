from __future__ import annotations

from uuid import UUID

import msgspec

from dooservice_protocol import EnvironmentState, OdooQueryArgs

from ...errors import EnvironmentNotRunningError
from ...odoo.endpoint import OdooEndpoint
from ..context import JobContext


class QueryOdoo:
    """`query.odoo`: a signed operation for a running environment's Odoo."""

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, OdooQueryArgs)
        environment = await ctx.sdk.environments.get(UUID(args.environment_id))
        if environment.runtime_state is not EnvironmentState.RUNNING or not environment.container_id:
            raise EnvironmentNotRunningError(args.environment_id)
        return msgspec.to_builtins(await OdooEndpoint(ctx.sdk.docker).ask(environment, args.token))
