"""The three jobs of a configuration session. None of them writes to Odoo.

`session.read` is answered inline because it is quick and a session cannot show anything
until it knows what it is looking at. The other two run a model, take as long as a model
takes, and come back through the results stream.
"""

from __future__ import annotations

import msgspec

from dooservice_protocol.jobs import SessionPlanArgs, SessionProposeArgs, SessionReadArgs
from dooservice_sdk.sessions.service import Account

from ..context import JobContext


def account_of(account) -> Account:
    """The organization's account as the SDK wants it, from what the job carried."""
    return Account(provider=account.provider, api_key=account.api_key, model=account.model)


class SessionRead:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, SessionReadArgs)
        reading = await ctx.sdk.sessions.read(args.environment_id)
        return msgspec.to_builtins(reading)


class SessionPlan:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, SessionPlanArgs)
        outcome = await ctx.sdk.sessions.plan(
            args.environment_id, args.purpose, args.reading, account_of(args.account)
        )
        return {"session_id": args.session_id, **msgspec.to_builtins(outcome)}


class SessionPropose:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, SessionProposeArgs)
        outcome = await ctx.sdk.sessions.propose(
            args.environment_id, args.purpose, args.reading, args.history, args.asked, account_of(args.account)
        )
        return {"session_id": args.session_id, "step_id": args.step_id, **msgspec.to_builtins(outcome)}
