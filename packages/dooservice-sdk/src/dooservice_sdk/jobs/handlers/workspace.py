"""`workspace.*`: an AI agent's workspace of a development environment's repository."""

from __future__ import annotations

from uuid import UUID

import msgspec

from dooservice_models import Environment, Project
from dooservice_protocol import WorkspaceArgs, WorkspaceReply

from ...sealing import Sealing
from ...workspaces.workspaces import AgentWorkspaces
from ..context import JobContext


class WorkspaceJob:
    """What every workspace operation reads first: its request, environment and project."""

    async def parts(self, ctx: JobContext) -> tuple[WorkspaceArgs, Environment, Project, AgentWorkspaces]:
        args = msgspec.convert(ctx.args, WorkspaceArgs)
        environment = await ctx.sdk.environments.get(UUID(args.environment_id))
        project = await ctx.sdk.projects.get_by_id(environment.project_id)
        return args, environment, project, AgentWorkspaces(ctx.sdk.git)

    @staticmethod
    def reply(answer: dict) -> dict:
        return msgspec.to_builtins(WorkspaceReply(answer=answer))


class WorkspaceOpen(WorkspaceJob):
    async def run(self, ctx: JobContext) -> dict:
        args, environment, project, workspaces = await self.parts(ctx)
        return self.reply(await workspaces.open(project, environment, args.workspace_id, ctx.reading()))


class WorkspaceListFiles(WorkspaceJob):
    async def run(self, ctx: JobContext) -> dict:
        args, _, project, workspaces = await self.parts(ctx)
        return self.reply(workspaces.files(project, args.workspace_id).listing(args.path))


class WorkspaceRead(WorkspaceJob):
    async def run(self, ctx: JobContext) -> dict:
        args, _, project, workspaces = await self.parts(ctx)
        return self.reply(workspaces.files(project, args.workspace_id).read(args.path))


class WorkspaceWrite(WorkspaceJob):
    async def run(self, ctx: JobContext) -> dict:
        args, _, project, workspaces = await self.parts(ctx)
        files = workspaces.files(project, args.workspace_id)
        return self.reply(files.delete(args.path) if args.delete else files.write(args.path, args.content))


class WorkspaceDiff(WorkspaceJob):
    async def run(self, ctx: JobContext) -> dict:
        args, _, project, workspaces = await self.parts(ctx)
        return self.reply(await workspaces.diff(project, args.workspace_id))


class WorkspacePublish(WorkspaceJob):
    """The token stays sealed until the moment it pushes."""

    async def run(self, ctx: JobContext) -> dict:
        args, environment, project, workspaces = await self.parts(ctx)
        token = Sealing(ctx.sdk.config.data_dir).open(args.sealed_token) if args.sealed_token else ""
        published = await workspaces.publish(
            project,
            environment,
            args.workspace_id,
            token,
            (args.message, args.author_name, args.author_email),
            (args.title, args.body, args.requested_by, args.language),
        )
        return self.reply(published)


class WorkspaceRemove(WorkspaceJob):
    async def run(self, ctx: JobContext) -> dict:
        args, _, project, workspaces = await self.parts(ctx)
        return self.reply(await workspaces.remove(project, args.workspace_id))
