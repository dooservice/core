"""The jobs of a project's brain. Reading and refreshing need no AI; drafting brings an account."""

from __future__ import annotations

import msgspec

from dooservice_protocol import BrainDraftArgs, BrainFactsArgs, BrainNoteArgs, BrainReadArgs, BrainReviewArgs

from ...brain import BrainService, ProcessDrafting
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
