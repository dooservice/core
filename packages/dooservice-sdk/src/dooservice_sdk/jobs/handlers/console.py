"""Opening and closing a terminal on one environment.

Production is refused here as well as in the orchestrator. The orchestrator is the
one that knows who is asking; this is the one that knows what it would be opening, and
until production has its own barriers a request that slipped past the first check must
still not reach a production container.
"""

from __future__ import annotations

import re
import socket
from uuid import UUID

import msgspec

from dooservice_models import Environment, EnvironmentMode, RuntimeState
from dooservice_protocol import ConsoleCloseArgs, ConsoleOpenArgs

from ...code import CodePublisher
from ...console import OperatorWorkspace
from ...console.control import Publish
from ...console.history import ConversationHistory
from ...environments import odoo_conf
from ...errors import (
    ConsoleNotAllowedError,
    ConsolesUnavailableError,
    EnvironmentNotRunningError,
    OperatorImageMissingError,
)
from ...sealing import Sealing
from ..context import JobContext

SESSION_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")
LANGUAGE = re.compile(r"^[a-z]{2,3}([_-][A-Za-z]{2})?$")


class ConsoleOpen:
    async def run(self, ctx: JobContext) -> dict:
        if ctx.consoles is None:
            raise ConsolesUnavailableError()
        args = msgspec.convert(ctx.args, ConsoleOpenArgs)
        if not SESSION_ID.match(args.session_id):
            raise ConsoleNotAllowedError("the session id is not one this agent accepts")
        environment = await ctx.sdk.environments.get(UUID(args.environment_id))
        if environment.mode == EnvironmentMode.PRODUCTION:
            raise ConsoleNotAllowedError("production environments are not open to consoles yet")
        if environment.runtime_state != RuntimeState.RUNNING or not environment.container_id:
            raise EnvironmentNotRunningError(args.environment_id)

        if not ctx.consoles.serves_operators:
            raise ConsolesUnavailableError()
        if not ctx.consoles.operator_images().has(environment.odoo_version):
            raise OperatorImageMissingError(environment.odoo_version)
        workspace, remote_url = await self.workspace(ctx, environment)
        workspace.language = args.language if LANGUAGE.match(args.language) else ""
        workspace.author_name = args.author_name.replace("\n", " ").strip()
        workspace.author_email = args.author_email.strip() if "@" in args.author_email else ""
        history = ConversationHistory(ctx.sdk.config.data_dir).of_person(args.environment_id, args.user_id)
        workspace.history_dir = str(history) if history else None
        workspace.resume = args.resume
        workspace.ai_mode = args.ai_mode
        target = ctx.consoles.operator_target(args, workspace, remote_url, self.publisher(ctx, args, environment))
        return await ctx.consoles.open(args, target)

    @staticmethod
    def publisher(ctx: JobContext, args: ConsoleOpenArgs, environment: Environment) -> Publish | None:
        """What `dooservice publish` runs, for a session opened by somebody who may publish.

        The token is kept sealed here, and opened only for the moment it pushes.
        """
        if not args.sealed_token:
            return None
        sealed = args.sealed_token

        async def publish(title: str, body: str) -> dict:
            project = await ctx.sdk.projects.get_by_id(environment.project_id)
            token = Sealing(ctx.sdk.config.data_dir).open(sealed)
            publisher = CodePublisher(ctx.sdk.git)
            return await publisher.publish(project, environment, token, title, body, args.language)

        return publish

    async def workspace(self, ctx: JobContext, environment: Environment) -> tuple[OperatorWorkspace, str | None]:
        project = await ctx.sdk.projects.get_by_id(environment.project_id)
        env_root = ctx.sdk.config.projects_dir / project.name / environment.name
        addons_dir = ctx.sdk.git.where.addons_dir(project.name, environment.name)
        has_repository = environment.has_repository and (addons_dir / ".git").is_dir()
        remote_url = f"git@github.com:{project.repo_full_name}.git" if project.repo_full_name else None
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
            addons_path=odoo_conf.read_addons_path(env_root / "config" / "odoo.conf"),
            addons_dir=str(addons_dir) if has_repository else None,
            filestore_volume=f"odoo_data_{environment.id.hex}",
            environment_container=environment.container(),
            image=ctx.sdk.pins.operator(environment.odoo_version),
        )
        return workspace, remote_url


class ConsoleClose:
    async def run(self, ctx: JobContext) -> dict:
        if ctx.consoles is None:
            raise ConsolesUnavailableError()
        args = msgspec.convert(ctx.args, ConsoleCloseArgs)
        return await ctx.consoles.close(args.session_id, args.reason)
