"""The jobs of a project's brain. Reading needs no AI; drafting, asking and reading a request back bring an account."""

from __future__ import annotations

import msgspec

from dooservice_protocol import (
    BrainAskArgs,
    BrainDraftArgs,
    BrainFactsArgs,
    BrainNoteArgs,
    BrainReadArgs,
    BrainReviewArgs,
    BrainUnderstandArgs,
)

from ...brain import BrainAnswering, BrainService, ProcessDrafting, RequestUnderstanding
from ...sealing import Sealing
from ..context import JobContext


class BrainJobs:
    @staticmethod
    def service(ctx: JobContext) -> BrainService:
        return BrainService(ctx.sdk.docker, ctx.sdk.config.projects_dir)


class BrainFacts:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, BrainFactsArgs)
        return await BrainJobs.service(ctx).refresh(args.project_name, args.reason)


class BrainRead:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, BrainReadArgs)
        return BrainJobs.service(ctx).read(args.project_name, args.part)


class BrainDraft:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, BrainDraftArgs)
        drafting = ProcessDrafting(ctx.sdk.config.projects_dir, Sealing(ctx.sdk.config.data_dir))
        return await drafting.run(args)


class BrainReview:
    async def run(self, ctx: JobContext) -> dict:
        return BrainJobs.service(ctx).review(msgspec.convert(ctx.args, BrainReviewArgs))


class BrainNote:
    async def run(self, ctx: JobContext) -> dict:
        return BrainJobs.service(ctx).note(msgspec.convert(ctx.args, BrainNoteArgs))


class BrainAsk:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, BrainAskArgs)
        return await BrainAnswering(ctx.sdk.config.projects_dir, Sealing(ctx.sdk.config.data_dir)).run(args)


class BrainUnderstand:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, BrainUnderstandArgs)
        return await RequestUnderstanding(ctx.sdk.config.projects_dir, Sealing(ctx.sdk.config.data_dir)).run(args)
