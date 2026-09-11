"""Opening and closing a terminal on one environment.

Production is refused here as well as in the orchestrator. The orchestrator is the
one that knows who is asking; this is the one that knows what it would be opening, and
until production has its own barriers a request that slipped past the first check must
still not reach a production container.
"""

from __future__ import annotations

from uuid import UUID

import msgspec

from dooservice_models import EnvironmentMode, RuntimeState
from dooservice_protocol import ConsoleCloseArgs, ConsoleOpenArgs

from ...errors import ConsoleNotAllowedError, ConsolesUnavailableError, EnvironmentNotRunningError
from ..context import JobContext


class ConsoleOpen:
    async def run(self, ctx: JobContext) -> dict:
        if ctx.consoles is None:
            raise ConsolesUnavailableError()
        args = msgspec.convert(ctx.args, ConsoleOpenArgs)
        environment = await ctx.sdk.environments.get(UUID(args.environment_id))
        if environment.mode == EnvironmentMode.PRODUCTION:
            raise ConsoleNotAllowedError("production environments are not open to consoles yet")
        if environment.runtime_state != RuntimeState.RUNNING or not environment.container_id:
            raise EnvironmentNotRunningError(args.environment_id)
        return await ctx.consoles.open(args, environment.container_id)


class ConsoleClose:
    async def run(self, ctx: JobContext) -> dict:
        if ctx.consoles is None:
            raise ConsolesUnavailableError()
        args = msgspec.convert(ctx.args, ConsoleCloseArgs)
        return await ctx.consoles.close(args.session_id, args.reason)
