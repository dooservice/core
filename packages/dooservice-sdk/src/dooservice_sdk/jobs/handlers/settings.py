"""Reading and changing where this agent keeps its backups.

Only backups. Everything else about a server — its domain, its proxy, the DNS account
that answers for it — is settled when it is installed, because the proxy cannot come
up without it; a screen would be offering to change what is already load-bearing by
the time anyone sees it. Backups are the exception: nothing depends on them at boot,
and where they go is a decision an organization makes later, about storage it owns.

`agent.toml` seeds this the first time the agent boots; after that it lives in the
agent's own database, so a restart does not undo what the dashboard set.

The bucket key travels as it is. Whoever can open this screen can already change
where every backup on the machine goes, so hiding the current value from them buys
nothing and costs the ordinary thing: seeing what is set before changing it.
"""

from __future__ import annotations

import msgspec

from dooservice_db_agent import AgentSettingsRepository
from dooservice_protocol import AgentSettingsSetArgs

from ..context import JobContext


class QueryAgentSettings:
    async def run(self, ctx: JobContext) -> dict:
        return {"settings": await AgentSettingsRepository.get()}


class AgentSettingsSet:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, AgentSettingsSetArgs)
        stored = await AgentSettingsRepository.get()

        if args.s3 is not None:
            stored["s3"] = args.s3

        await AgentSettingsRepository.save(stored)
        ctx.sdk.config.apply(stored)
        return {"settings": stored}
