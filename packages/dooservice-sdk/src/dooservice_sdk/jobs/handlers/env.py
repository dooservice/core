from __future__ import annotations

import logging
from uuid import UUID

import msgspec

from dooservice_db_agent import EnvironmentRepository, ProjectRepository, ProxyConfigRepository
from dooservice_models import CONTAINER_STOP_TIMEOUT_SECONDS, BackupType, Environment, EnvironmentMode, RuntimeState
from dooservice_protocol import (
    BackupPolicyUpdateArgs,
    EnvCloneArgs,
    EnvDeleteArgs,
    EnvProvisionArgs,
    EnvRebuildArgs,
    EnvStartArgs,
    EnvStopArgs,
    WorkersUpdateArgs,
)
from dooservice_sdk.environments.modules import ModuleScan
from dooservice_sdk.environments.odoo_conf import OdooConf

from ...backup.cloning import ClonedBackup
from ...environments.rollback import EnvironmentRollback
from ...errors import RepositoryNotLinkedError
from ..context import JobContext

log = logging.getLogger(__name__)


class ProvisionSupport:
    @staticmethod
    async def cleanup_failed_provision(ctx: JobContext, env: Environment) -> None:
        """Everything the job made for `env` taken away, as if it had never started."""
        failed = await EnvironmentRollback(ctx.sdk.environments).undo(env, ctx.leftovers)
        if failed:
            log.warning("Rollback of %s left its %s behind", env.name, ", ".join(failed))

    @staticmethod
    async def run_infrastructure_steps(ctx: JobContext, env: Environment, primary_domain: str = "") -> Environment:
        await ctx.progress("Recording hostname", 15)
        env, proxy = await ctx.sdk.environments.configure_dns(env, primary_domain)
        await ctx.progress("Provisioning PostgreSQL", 25)
        await ctx.sdk.environments.provision_postgres(env)
        await ctx.progress("Configuring connection pooler", 40)
        await ctx.sdk.environments.configure_pooler(env)
        await ctx.progress("Initializing Odoo database", 55)
        await ctx.sdk.environments.initialize_database(env, proxy)
        await ctx.progress("Creating container", 68)
        env = await ctx.sdk.environments.create_container(env, proxy)
        await ctx.progress("Starting container", 78)
        await ctx.sdk.environments.start_container(env)
        await ctx.progress("Waiting for SSL certificate", 82)
        await ctx.sdk.environments.wait_for_ssl(env, proxy)
        return env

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
        env_root = ctx.sdk.config.projects_dir / project.name / env.name
        repo_url = f"git@github.com:{repo_full_name}.git"
        backend = await ctx.sdk.git.backend()
        result = await backend.fetch.clone(project.name, env.name, repo_url, branch or "", ctx.reading())
        env.branch = branch
        env.commit = result.commit
        OdooConf.write(
            env_root / "config" / "odoo.conf",
            env,
            ModuleScan.scan_environment(env_root),
            ctx.sdk.config.pgdog.default_pool_size,
        )
        if env.container_id:
            await ctx.sdk.docker.restart_container(env.container_id)
        return {
            "pending_submodules": result.pending_submodules,
            "submodules": await backend.submodules.describe(project.name, env.name),
        }


class EnvProvision:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, EnvProvisionArgs)
        await ctx.progress("Preparing configuration", 0)
        env = await ctx.sdk.environments.prepare_environment(
            args.project_name,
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
        code: dict = {}
        try:
            env = await ProvisionSupport.run_infrastructure_steps(ctx, env, args.primary_domain)
            if args.neutralize:
                await ctx.progress("Neutralizing database", 62)
                await ctx.sdk.environments.neutralize_database(env)
            if args.has_repository:
                await ctx.progress("Cloning repository", 85)
                code = await ProvisionSupport.clone_repo(ctx, env, args.repo_full_name, args.branch)
            await ctx.progress("Saving environment", 95)
            env = await ctx.sdk.environments.save_environment(env)
        except Exception:
            await ProvisionSupport.cleanup_failed_provision(ctx, env)
            raise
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
        code: dict = {}
        try:
            await ctx.progress("Recording hostname", 10)
            target_env, proxy = await ctx.sdk.environments.configure_dns(target_env, args.primary_domain)
            await ctx.progress("Provisioning PostgreSQL", 20)
            await ctx.sdk.environments.provision_postgres(target_env)
            await ctx.progress("Configuring connection pooler", 30)
            await ctx.sdk.environments.configure_pooler(target_env)
            fetched = False
            if args.backup_id:
                await ctx.progress("Taking the backup", 40)
                path, fetched = await ClonedBackup(ctx.sdk.backups).file(args.backup_id, source_env, args.origin)
                if fetched:
                    ctx.leaving(path)
            else:
                await ctx.progress("Exporting source data", 40)
                temp_dir, temp_filename = await ctx.sdk.environments.dump_environment_data(
                    source_env, ctx.sdk.config.projects_dir
                )
                path = temp_dir / temp_filename
                ctx.leaving(path)
            await ctx.progress("Importing data", 55)
            await ctx.sdk.environments.load_environment_data(
                target_env, path.parent, path.name, neutralize=args.neutralize
            )
            if args.backup_id and fetched:
                path.unlink(missing_ok=True)
            await ctx.progress("Creating container", 68)
            target_env = await ctx.sdk.environments.create_container(target_env, proxy)
            await ctx.progress("Starting container", 78)
            await ctx.sdk.environments.start_container(target_env)
            await ctx.progress("Waiting for SSL certificate", 82)
            await ctx.sdk.environments.wait_for_ssl(target_env, proxy)
            if target_env.has_repository:
                branch = args.branch or source_env.branch
                project = await ProjectRepository.get_by_id(source_env.project_id)
                await ctx.progress("Cloning repository", 88)
                code = await ProvisionSupport.clone_repo(ctx, target_env, project.repo_full_name, branch)
                if args.neutralize:
                    await ctx.progress("Neutralizing custom modules", 92)
                    await ctx.sdk.environments.neutralize_database(target_env)
            await ctx.progress("Saving environment", 95)
            target_env = await ctx.sdk.environments.save_environment(target_env)
        except Exception:
            await ProvisionSupport.cleanup_failed_provision(ctx, target_env)
            raise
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
        await EnvironmentRepository.update_runtime_state(env.id, RuntimeState.PROVISIONING)
        try:
            return await self.rebuild(ctx, env, project)
        except Exception:
            await EnvironmentRepository.update_runtime_state(env.id, RuntimeState.FAILED)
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
                env, project.name, backup_type=BackupType.FULL, description="Before rebuilding the environment"
            )
        await ctx.progress("Stopping container", 5)
        if env.container_id:
            await ctx.sdk.docker.stop_container(env.container(), timeout=CONTAINER_STOP_TIMEOUT_SECONDS)
            await ctx.sdk.docker.remove_container(env.container(), force=True)

        await ctx.progress("Dropping database", 20)
        await ctx.sdk.docker.remove_volume(f"odoo_data_{env.id.hex}")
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
            env_root = ctx.sdk.config.projects_dir / project.name / env.name
            backend = await ctx.sdk.git.backend()
            result = await backend.fetch.pull(project.name, env.name, env.branch or "", ctx.reading())
            env.commit = result.commit
            OdooConf.write(
                env_root / "config" / "odoo.conf",
                env,
                ModuleScan.scan_environment(env_root),
                ctx.sdk.config.pgdog.default_pool_size,
            )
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
        await ctx.sdk.environments.delete(env_id)
        if args.expired:
            ctx.sdk.status.expire(released)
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


class BackupPolicyUpdate:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, BackupPolicyUpdateArgs)
        env_id = UUID(args.environment_id)
        env = await EnvironmentRepository.get(env_id)
        env.config.auto_backup_enabled = args.auto_backup_enabled
        await EnvironmentRepository.update_config(env_id, env.config)
        return {"auto_backup_enabled": env.config.auto_backup_enabled}
