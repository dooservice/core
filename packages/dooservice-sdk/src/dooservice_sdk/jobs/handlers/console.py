"""Opening and closing a terminal on one environment.

Production has a barrier here as well as in the orchestrator. The orchestrator knows who
is asking and what their organization allows; this knows what it would be opening. A
production environment opens only when the request says it means production, the AI
tools only when it also says the organization allows them, and always without the
repository, without publishing and with the database read only.
"""

from __future__ import annotations

import socket
from uuid import UUID

import msgspec

from dooservice_models import Environment, EnvironmentMode, EnvironmentState
from dooservice_protocol import ConsoleAllowChangesArgs, ConsoleCloseArgs, ConsoleOpenArgs

from ...code import CodePublisher, PublishInput, PublishResult
from ...console import OperatorWorkspace
from ...console.control import Publish, PublishRequest
from ...console.history import ConversationHistory
from ...console.pool_mounts import PoolMounts
from ...console.production_access import ProductionAccess
from ...console.read_role import ConsoleReadRole
from ...environments.odoo_conf import OdooConf
from ...errors import (
    ConsoleNotAllowedError,
    ConsolesUnavailableError,
    EnvironmentNotRunningError,
    OperatorImageMissingError,
)
from ...sealing import Sealing
from ..context import JobContext
from .constants import LETTERS, LOWERCASE, SESSION_ID_CHARACTERS, SESSION_ID_MAX_LENGTH


class ConsoleNames:
    """What a console request may call its session and the language it answers in."""

    @staticmethod
    def session_id(value: str) -> bool:
        return 0 < len(value) <= SESSION_ID_MAX_LENGTH and set(value) <= SESSION_ID_CHARACTERS

    @staticmethod
    def language(value: str) -> bool:
        """`es`, `pt`, `es-PE` or `pt_BR`."""
        language, separator, region = value.replace("_", "-").partition("-")
        return (
            2 <= len(language) <= 3
            and set(language) <= LOWERCASE
            and (not separator or (len(region) == 2 and set(region) <= LETTERS))
        )


class ConsoleOpen:
    async def run(self, ctx: JobContext) -> dict:
        if ctx.consoles is None:
            raise ConsolesUnavailableError()
        args = msgspec.convert(ctx.args, ConsoleOpenArgs)
        if not ConsoleNames.session_id(args.session_id):
            raise ConsoleNotAllowedError("the session id is not one this agent accepts")
        environment = await ctx.sdk.environments.get(UUID(args.environment_id))
        production = environment.mode == EnvironmentMode.PRODUCTION
        if production and not args.production:
            raise ConsoleNotAllowedError("a production environment opens only when the request says it means it")
        if production and args.tool.is_ai and not args.production_ai:
            raise ConsoleNotAllowedError("the AI tools are not allowed on this organization's production")
        if environment.runtime_state != EnvironmentState.RUNNING or not environment.container_id:
            raise EnvironmentNotRunningError(args.environment_id)

        if not ctx.consoles.serves_operators:
            raise ConsolesUnavailableError()
        if not ctx.consoles.operator_images().has(environment.odoo_version):
            raise OperatorImageMissingError(environment.odoo_version)
        workspace, remote_url = await self.workspace(ctx, environment)
        workspace.language = args.language if ConsoleNames.language(args.language) else ""
        workspace.author_name = args.author_name.replace("\n", " ").strip()
        workspace.author_email = args.author_email.strip() if "@" in args.author_email else ""
        history = ConversationHistory(ctx.sdk.config.data_dir).of_person(args.environment_id, args.user_id)
        workspace.history_dir = str(history) if history else None
        workspace.resume = args.resume
        publisher = None if production else self.publisher(ctx, args, environment)
        access = ProductionAccess(ConsoleReadRole(ctx.sdk.services.pg, ctx.sdk.pgdog), args.session_id, workspace)
        target = ctx.consoles.operator_target(args, workspace, remote_url, publisher, access if production else None)
        return await ctx.consoles.open(args, target)

    @staticmethod
    def publisher(ctx: JobContext, args: ConsoleOpenArgs, environment: Environment) -> Publish | None:
        """What `dooservice publish` runs, for a session opened by somebody who may publish.

        The token is kept sealed here, and opened only for the moment it pushes.
        """
        if not args.sealed_token:
            return None
        sealed = args.sealed_token
        consoles = ctx.consoles

        async def publish(request: PublishRequest) -> PublishResult:
            project = await ctx.sdk.projects.get_by_id(environment.project_id)
            token = Sealing(ctx.sdk.config.data_dir).open(sealed)
            asked = PublishInput(
                title=request.title,
                body=request.body,
                session=args.session_id,
                draft=request.draft,
                tests=request.tests,
                requested_by=args.author_name,
                language=args.language,
            )
            published = await CodePublisher(ctx.sdk.git).publish(project, environment, token, asked)
            if consoles is not None:
                await consoles.announce(args.session_id, published)
            return published

        return publish

    async def workspace(self, ctx: JobContext, environment: Environment) -> tuple[OperatorWorkspace, str | None]:
        project = await ctx.sdk.projects.get_by_id(environment.project_id)
        env_root = ctx.sdk.config.projects_dir / project.name / environment.name
        addons_dir = ctx.sdk.git.where.addons_dir(project.name, environment.name)
        has_repository = (
            environment.mode != EnvironmentMode.PRODUCTION
            and environment.has_repository
            and (addons_dir / ".git").is_dir()
        )
        remote_url = f"git@github.com:{project.repo_full_name}.git" if project.repo_full_name else None
        pools = await PoolMounts(ctx.sdk.git.where).of(project.name, remote_url, addons_dir) if has_repository else []
        workspace = OperatorWorkspace(
            environment_id=str(environment.id),
            environment_name=environment.name,
            project_name=project.name,
            stage=environment.mode.value,
            odoo_version=environment.odoo_version,
            server=socket.gethostname(),
            branch=environment.branch or "",
            build_url=f"https://{environment.config.primary_domain}" if environment.config.primary_domain else "",
            database=environment.config.pg_db_name,
            database_user=environment.config.pg_db_user,
            database_password=environment.config.pg_db_password,
            database_host=environment.config.pg_db_host,
            database_port=environment.config.pg_db_port,
            addons_path=OdooConf.read_addons_path(env_root / "config" / "odoo.conf"),
            addons_dir=str(addons_dir) if has_repository else None,
            filestore_volume=f"odoo_data_{environment.id.hex}",
            environment_container=environment.container(),
            image=ctx.sdk.pins.operator(environment.odoo_version),
            pools=pools,
        )
        return workspace, remote_url


class ConsoleClose:
    async def run(self, ctx: JobContext) -> dict:
        if ctx.consoles is None:
            raise ConsolesUnavailableError()
        args = msgspec.convert(ctx.args, ConsoleCloseArgs)
        return await ctx.consoles.close(args.session_id, args.reason)


class ConsoleAllowChanges:
    async def run(self, ctx: JobContext) -> dict:
        if ctx.consoles is None:
            raise ConsolesUnavailableError()
        args = msgspec.convert(ctx.args, ConsoleAllowChangesArgs)
        return await ctx.consoles.allow_changes(args.session_id, args.until)
