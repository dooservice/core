"""The jobs that bring an AI account: each opens its key in memory and asks one agent."""

from __future__ import annotations

import msgspec

from dooservice_protocol import (
    AnswerArgs,
    CasesArgs,
    ClassifyArgs,
    CompareArgs,
    InterviewArgs,
    PlanArgs,
    ProposeArgs,
    TemplateArgs,
    UnderstandArgs,
)

from ...business import (
    Answering,
    Casing,
    Classifying,
    Comparing,
    Interviewing,
    Planning,
    Proposing,
    Templating,
    Understanding,
)
from ..context import JobContext
from .business_reading import BusinessJobs


class BusinessPropose:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, ProposeArgs)
        return msgspec.to_builtins(await Proposing(BusinessJobs.sealing(ctx)).run(args))


class BusinessCases:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, CasesArgs)
        return msgspec.to_builtins(await Casing(BusinessJobs.sealing(ctx)).run(args))


class BusinessClassify:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, ClassifyArgs)
        return msgspec.to_builtins(await Classifying(BusinessJobs.sealing(ctx)).run(args))


class BusinessAnswer:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, AnswerArgs)
        environment, project = (None, "")
        if args.environment:
            environment, project = await BusinessJobs.service(ctx).located(args.environment)
        answering = Answering(BusinessJobs.sealing(ctx), BusinessJobs.bridges(ctx))
        return msgspec.to_builtins(await answering.run(args, environment, project))


class BusinessUnderstand:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, UnderstandArgs)
        return msgspec.to_builtins(await Understanding(BusinessJobs.sealing(ctx)).run(args))


class BusinessPlan:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, PlanArgs)
        environment, project = (None, "")
        if args.environment:
            environment, project = await BusinessJobs.service(ctx).located(args.environment)
        planning = Planning(BusinessJobs.sealing(ctx), BusinessJobs.bridges(ctx))
        return msgspec.to_builtins(await planning.run(args, environment, project))


class BusinessInterview:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, InterviewArgs)
        return msgspec.to_builtins(await Interviewing(BusinessJobs.sealing(ctx)).run(args))


class BusinessTemplate:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, TemplateArgs)
        return msgspec.to_builtins(await Templating(BusinessJobs.sealing(ctx)).run(args))


class BusinessCompare:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, CompareArgs)
        return msgspec.to_builtins(await Comparing(BusinessJobs.sealing(ctx)).run(args))
