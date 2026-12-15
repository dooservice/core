from __future__ import annotations

import asyncio
from collections.abc import Awaitable
import logging
from uuid import UUID

import msgspec

from dooservice_db_agent import EnvironmentRepository, ProjectRepository, ProxyConfigRepository
from dooservice_models import (
    CONTAINER_STOP_TIMEOUT_SECONDS,
    BackupSource,
    BackupType,
    Environment,
    EnvironmentMode,
    EnvironmentState,
    ProxyConfig,
)
from dooservice_protocol import (
    EnvCloneArgs,
    EnvDeleteArgs,
    EnvProvisionArgs,
    EnvRebuildArgs,
    EnvRestartArgs,
    EnvStartArgs,
    EnvStopArgs,
    WorkersUpdateArgs,
)

from ...environments import RemovalSteps
from ...environments.odoo import OdooContainer
from ...environments.rollback import EnvironmentRollback
from ...errors import RepositoryNotLinkedError
from ..context import JobContext
from .clone_data import EnvCloneData

log = logging.getLogger(__name__)


class ProvisionSupport:
    @staticmethod
    async def cleanup_failed_provision(ctx: JobContext, env: Environment) -> None:
        """Everything the job made for `env` taken away, as if it had never started."""
        failed = await EnvironmentRollback(ctx.sdk.environments).undo(env, ctx.leftovers)
        if failed:
            log.warning("Rollback of %s left its %s behind", env.name, ", ".join(failed))

    @staticmethod
    async def set_up_database_access(ctx: JobContext, env: Environment, primary_domain: str) -> ProxyConfig:
        await ctx.progress("Recording hostname", 10)
        env, proxy = await ctx.sdk.environments.configure_dns(env, primary_domain)
        await ctx.progress("Provisioning PostgreSQL", 20)
        await ctx.sdk.environments.provision_postgres(env)
        await ctx.progress("Configuring connection pooler", 30)
        await ctx.sdk.environments.configure_pooler(env)
        return proxy

    @staticmethod
    async def side_by_side[First, Second](first: Awaitable[First], second: Awaitable[Second]) -> tuple[First, Second]:
        """Both steps run to their end before a failure is raised, so a rollback never
        removes what the other one is still writing."""
        one, other = await asyncio.gather(first, second, return_exceptions=True)
        if isinstance(one, BaseException):
            raise one
        if isinstance(other, BaseException):
            raise other
        return one, other

    @staticmethod
    async def finish(ctx: JobContext, env: Environment, proxy: ProxyConfig, neutralize: bool) -> Environment:
        """One container, created with its final odoo.conf, neutralized before it ever runs."""
        await ctx.progress("Creating container", 70)
        env = await ctx.sdk.environments.create_container(env, proxy)
        if neutralize:
            await ctx.progress("Neutralizing database", 78)
            await ctx.sdk.environments.neutralize_database(env)
        await ctx.progress("Starting container", 85)
        await ctx.sdk.environments.start_container(env)
        await ctx.progress("Saving environment", 90)
        return await ctx.sdk.environments.save_environment(env)

    @staticmethod
    async def clone_repo(ctx: JobContext, env: Environment, repo_full_name: str | None, branch: str | None) -> dict:
        """Clone the project's repository; no branch means the repository's default one.

        Each repository is read with what the job says opens it: the account's token for
        the private ones it only collaborates on, a key for everything else. What comes
        back is what the job reports: the submodules nobody could read, and every one of
        them as it is on disk now.
        """
        project = await ProjectRepository.get_by_id(env.project_id)
        if not repo_full_name:
            raise RepositoryNotLinkedError(project.name)
        repo_url = f"git@github.com:{repo_full_name}.git"
        backend = await ctx.sdk.git.backend()
        result = await backend.fetch.clone(project.name, env.name, repo_url, branch or "", ctx.reading())
        env.branch = branch
        env.commit = result.commit
        return {
            "pending_submodules": result.pending_submodules,
            "submodules": await backend.submodules.describe(project.name, env.name),
        }

    @staticmethod
    async def no_code() -> dict:
        return {}


class EnvProvision:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, EnvProvisionArgs)
        await ctx.progress("Preparing configuration", 0)
        project = await ProjectRepository.get_by_name(args.project_name)
        env = ctx.sdk.environments.build_environment(
            project,
            EnvironmentMode(args.mode),
            environment_id=args.environment_id,
            odoo_version=args.odoo_version,
            admin_email=args.admin_email,
            admin_password=args.admin_password,
            timezone=args.timezone,
            language=args.language,
            has_repository=args.has_repository,
            base_workers=args.base_workers,
        )
        env.config.auto_backup_enabled = args.auto_backup_enabled
        ctx.creating(env)
        try:
            proxy = await ProvisionSupport.set_up_database_access(ctx, env, args.primary_domain)
            await ctx.progress("Initializing Odoo database and cloning repository", 45)
            _, code = await ProvisionSupport.side_by_side(
                ctx.sdk.environments.initialize_database(env, proxy),
                ProvisionSupport.clone_repo(ctx, env, args.repo_full_name, args.branch)
                if args.has_repository
                else ProvisionSupport.no_code(),
            )
            env = await ProvisionSupport.finish(ctx, env, proxy, args.neutralize)
        except Exception:
            await ProvisionSupport.cleanup_failed_provision(ctx, env)
            raise
        await ctx.progress("Waiting for SSL certificate", 95)
        await ctx.sdk.environments.wait_for_ssl(env, proxy)
        if ctx.scheduler is not None:
            ctx.scheduler.register(env.id, env.project_id, env.config.timezone)
        return {"environment_id": str(env.id), "name": env.name, "pending_submodules": [], **code}


class EnvClone:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, EnvCloneArgs)
        await ctx.progress("Preparing clone", 0)
        target_env, source_env = await ctx.sdk.environments.prepare_clone(
            UUID(args.source_environment_id),
            EnvironmentMode(args.mode),
            environment_id=args.environment_id,
            base_workers=args.base_workers,
        )
        ctx.creating(target_env)
        with_code = target_env.has_repository
        try:
            proxy = await ProvisionSupport.set_up_database_access(ctx, target_env, args.primary_domain)
            await ctx.progress("Importing data and cloning repository", 40)
            project = await ProjectRepository.get_by_id(source_env.project_id)
            data = EnvCloneData(ctx, args, source_env, target_env, neutralize=args.neutralize and not with_code)
            _, code = await ProvisionSupport.side_by_side(
                data.copy(),
                ProvisionSupport.clone_repo(ctx, target_env, project.repo_full_name, args.branch or source_env.branch)
                if with_code
                else ProvisionSupport.no_code(),
            )
            target_env = await ProvisionSupport.finish(ctx, target_env, proxy, args.neutralize and with_code)
        except Exception:
            await ProvisionSupport.cleanup_failed_provision(ctx, target_env)
            raise
        await ctx.progress("Waiting for SSL certificate", 95)
        await ctx.sdk.environments.wait_for_ssl(target_env, proxy)
        if ctx.scheduler is not None:
            ctx.scheduler.register(target_env.id, target_env.project_id, target_env.config.timezone)
        return {"environment_id": str(target_env.id), "name": target_env.name, "pending_submodules": [], **code}


class EnvRebuild:
    async def run(self, ctx: JobContext) -> dict:
        async with ctx.changing_code(ctx.args["environment_id"]):
            return await self.perform(ctx)

    async def perform(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, EnvRebuildArgs)
        env_id = UUID(args.environment_id)

        env = await EnvironmentRepository.get(env_id)
        project = await ProjectRepository.get_by_id(env.project_id)
        await EnvironmentRepository.update_runtime_state(env.id, EnvironmentState.PROVISIONING)
        try:
            return await self.rebuild(ctx, env, project)
        except Exception:
            await EnvironmentRepository.update_runtime_state(env.id, EnvironmentState.FAILED)
            raise

    async def rebuild(self, ctx: JobContext, env: Environment, project) -> dict:
        """Start an environment over from an empty database, production with a copy first.

        A rebuild drops the database and the filestore. On production that is the
        business's data, so a full backup is taken before anything is dropped, and if it
        cannot be taken the rebuild does not happen. A development environment is what a
        rebuild is for and is started over as it is.
        """
        if env.mode == EnvironmentMode.PRODUCTION:
            await ctx.progress("Taking a backup before rebuilding", 2)
            await ctx.sdk.backups.create(
                env,
                project.name,
                backup_type=BackupType.FULL,
                description="Before rebuilding the environment",
                source=BackupSource.PRE_DEPLOY,
            )
        await ctx.progress("Stopping container", 5)
        if env.container_id:
            await ctx.sdk.docker.stop_container(env.container(), timeout=CONTAINER_STOP_TIMEOUT_SECONDS)
            await ctx.sdk.docker.remove_container(env.container(), force=True)

        await ctx.progress("Dropping database", 20)
        await ctx.sdk.docker.remove_volume(OdooContainer.data_volume(env))
        await ctx.sdk.environments.remove_pooler(env)
        await ctx.sdk.environments.deprovision_postgres(env)

        await ctx.progress("Re-provisioning PostgreSQL", 38)
        await ctx.sdk.environments.provision_postgres(env)

        await ctx.progress("Configuring connection pooler", 50)
        await ctx.sdk.environments.configure_pooler(env)

        proxy_config = await ProxyConfigRepository.get_or_default()

        await ctx.progress("Initializing Odoo database", 62)
        await ctx.sdk.environments.initialize_database(env, proxy_config)

        await ctx.progress("Creating container", 78)
        env = await ctx.sdk.environments.create_container(env, proxy_config)

        code: dict = {}
        if env.has_repository and project.repo_full_name:
            await ctx.progress("Updating repository", 88)
            backend = await ctx.sdk.git.backend()
            result = await backend.fetch.pull(project.name, env.name, env.branch or "", ctx.reading())
            env.commit = result.commit
            ctx.sdk.environments.write_conf(env, project.name)
            await EnvironmentRepository.update_git(env.id, branch=env.branch, commit=result.commit)
            code = {
                "pending_submodules": result.pending_submodules,
                "submodules": await backend.submodules.describe(project.name, env.name),
            }

        await ctx.progress("Starting container", 94)
        await ctx.sdk.environments.start_container(env)

        await EnvironmentRepository.update_container_id(env.id, env.container())
        env.start()
        await EnvironmentRepository.update_runtime_state(env.id, env.runtime_state)
        return {"environment_id": str(env.id), "runtime_state": env.runtime_state.value, **code}


class EnvStart:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, EnvStartArgs)
        env = await ctx.sdk.environments.start(UUID(args.environment_id))
        return {"environment_id": str(env.id), "runtime_state": env.runtime_state.value}


class EnvStop:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, EnvStopArgs)
        env = await ctx.sdk.environments.stop(UUID(args.environment_id))
        return {"environment_id": str(env.id), "runtime_state": env.runtime_state.value}


class EnvRestart:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, EnvRestartArgs)
        env = await ctx.sdk.environments.restart(UUID(args.environment_id))
        return {"environment_id": str(env.id), "runtime_state": env.runtime_state.value}


class EnvDelete:
    async def run(self, ctx: JobContext) -> dict:
        async with ctx.changing_code(ctx.args["environment_id"]):
            return await self.perform(ctx)

    async def perform(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, EnvDeleteArgs)
        env_id = UUID(args.environment_id)
        if ctx.scheduler is not None:
            ctx.scheduler.unregister(env_id)
        # Read before deleting, and report back: the DNS records belong to the
        # orchestrator now, and these names are the only record of what to remove.
        # Nobody else can reconstruct them once the environment is gone.
        env = await ctx.sdk.environments.get(env_id)
        released = [name for name in (env.config.primary_domain,) if name]
        if env.config.custom_domain is not None:
            released.append(env.config.custom_domain.domain)
        steps = RemovalSteps(f"environment {env.name}")
        await steps.run("start postgres and pgdog", ctx.sdk.bootstrap.ensure_databases())
        await ctx.sdk.environments.delete(env_id, steps)
        if args.expired:
            ctx.sdk.status.expire(released)
        steps.conclude()
        return {"deleted": True, "released_domains": released}


class WorkersUpdate:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, WorkersUpdateArgs)
        env_id = UUID(args.environment_id)
        env = await EnvironmentRepository.get(env_id)
        env.config.base_workers = args.workers
        await EnvironmentRepository.update_config(env_id, env.config)
        await ctx.sdk.environments.update_pooler_workers(env)
        await ctx.sdk.environments.update_routing(env_id)
        return {"workers": env.config.base_workers}
