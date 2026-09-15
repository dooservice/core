"""Asking in an AI case, stopping one, and reading an environment's company profile.

Unlike a console, a case may read production. What makes that acceptable is decided here,
on the server, and not by whoever asked: the runner reads with a database user that cannot
write, sees no secrets, and never receives the environment's own credentials.
"""

from __future__ import annotations

import re
from uuid import UUID

import msgspec

from dooservice_models import Environment, RuntimeState
from dooservice_protocol import AiCaseStopArgs, AiCaseTurnArgs, AiProfileDiscoverArgs

from ...ai import CaseWorkspace
from ...errors import CasesUnavailableError, EnvironmentNotRunningError
from ..context import JobContext

LANGUAGE = re.compile(r"^[a-z]{2,3}([_-][A-Za-z]{2})?$")


class AiCaseTurn:
    async def run(self, ctx: JobContext) -> dict:
        if ctx.cases is None:
            raise CasesUnavailableError()
        args = msgspec.convert(ctx.args, AiCaseTurnArgs)
        environment = await ctx.sdk.environments.get(UUID(args.environment_id))
        if environment.runtime_state != RuntimeState.RUNNING:
            raise EnvironmentNotRunningError(args.environment_id)
        workspace = await self.workspace(ctx, environment, args.language)
        return await ctx.cases.turn(args, workspace)

    @staticmethod
    async def workspace(ctx: JobContext, environment: Environment, language: str) -> CaseWorkspace:
        project = await ctx.sdk.projects.get_by_id(environment.project_id)
        return CaseWorkspace(
            environment_id=str(environment.id),
            environment_name=environment.name,
            project_name=project.name,
            stage=environment.mode.value,
            odoo_version=environment.odoo_version,
            database=environment.config.pg_db_name,
            owner=environment.config.pg_db_user,
            owner_password=environment.config.pg_db_password,
            database_host=environment.config.pg_db_host,
            database_port=environment.config.pg_db_port,
            language=language if LANGUAGE.match(language) else "",
        )


class AiProfileDiscover:
    """Answered with the profile itself; the orchestrator waits longer for this than for a query."""

    async def run(self, ctx: JobContext) -> dict:
        if ctx.cases is None:
            raise CasesUnavailableError()
        args = msgspec.convert(ctx.args, AiProfileDiscoverArgs)
        environment = await ctx.sdk.environments.get(UUID(args.environment_id))
        if environment.runtime_state != RuntimeState.RUNNING:
            raise EnvironmentNotRunningError(args.environment_id)
        workspace = await AiCaseTurn.workspace(ctx, environment, "")
        return {"profile": await ctx.cases.discover_profile(workspace)}


class AiCaseStop:
    async def run(self, ctx: JobContext) -> dict:
        if ctx.cases is None:
            raise CasesUnavailableError()
        args = msgspec.convert(ctx.args, AiCaseStopArgs)
        return await ctx.cases.stop(args.case_id, args.reason)
