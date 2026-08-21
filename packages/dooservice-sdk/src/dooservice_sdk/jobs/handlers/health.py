from __future__ import annotations

from uuid import UUID

import msgspec

from dooservice_protocol.jobs import QueryDatabaseHealthArgs

from ..context import JobContext


class QueryDatabaseHealth:
    """What is making this environment's database big.

    Read-only. The report says what was found; deleting anything is a decision that
    belongs to whoever knows what the data is for.
    """

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, QueryDatabaseHealthArgs)
        environment = await ctx.sdk.environments.get(UUID(args.environment_id))
        return await ctx.sdk.health.of(environment.config.pg_db_name)
