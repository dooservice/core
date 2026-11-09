from __future__ import annotations

from uuid import UUID

import msgspec

from dooservice_protocol import EnvironmentState, OdooQueryArgs, OdooReply

from ...errors import EnvironmentNotRunningError
from ...odoo.shell import OdooShell
from ..context import JobContext


class QueryOdoo:
    """`query.odoo`: one ORM operation in a running environment's Odoo, as its admin user."""

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, OdooQueryArgs)
        environment = await ctx.sdk.environments.get(UUID(args.environment_id))
        if environment.runtime_state is not EnvironmentState.RUNNING or not environment.container_id:
            raise EnvironmentNotRunningError(args.environment_id)
        answer = await OdooShell(ctx.sdk.docker).run(environment, args)
        return msgspec.to_builtins(OdooReply(answer=answer))
