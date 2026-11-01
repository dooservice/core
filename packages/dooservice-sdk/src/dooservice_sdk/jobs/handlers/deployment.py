from __future__ import annotations

from uuid import UUID

import msgspec

from dooservice_db_agent import BackupRepository, DeploymentRepository, EnvironmentRepository, ProjectRepository
from dooservice_models import (
    CONTAINER_STOP_TIMEOUT_SECONDS,
    Backup,
    BackupState,
    DeploymentState,
    EnvironmentConfig,
    EnvironmentDeployment,
    EnvironmentState,
)
from dooservice_protocol import DeploymentsReply, EnvRollbackArgs, ListedDeployment, QueryDeploymentsArgs
from dooservice_sdk.environments.modules import ModuleScan
from dooservice_sdk.environments.odoo_conf import OdooConf

from ...errors import RollbackRefusedError
from ..context import JobContext


class EnvRollback:
    """Back to the code and the database of a revision, with a copy of today first.

    Refused before anything is touched when the revision's backup is gone or unusable:
    going back in code while keeping today's database is not going back, and doing it
    in silence is how somebody believes their data was restored when it was not. The
    restore itself takes a full backup of the environment as it is, so a rollback can be
    undone.
    """

    async def run(self, ctx: JobContext) -> dict:
        async with ctx.changing_code(ctx.args["environment_id"]):
            return await self.perform(ctx)

    async def perform(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, EnvRollbackArgs)
        env_id = UUID(args.environment_id)
        env = await EnvironmentRepository.get(env_id)
        project = await ProjectRepository.get_by_id(env.project_id)
        deployment = await DeploymentRepository.get_revision(env_id, args.revision)
        backup = await self.backup_of(deployment)

        await EnvironmentRepository.update_runtime_state(env_id, EnvironmentState.PROVISIONING)
        try:
            if backup is not None:
                await ctx.progress("Restoring database", 10)
                await ctx.sdk.backups.restore(backup, env, project.name)

            await ctx.progress("Stopping container", 50)
            if env.container_id:
                await ctx.sdk.docker.stop_container(
                    env.container_id,
                    timeout=CONTAINER_STOP_TIMEOUT_SECONDS,
                )

            if deployment.commit_before is not None and env.has_repository:
                await ctx.progress("Reverting code", 60)
                env_root = ctx.sdk.config.projects_dir / project.name / env.name
                restored_config = msgspec.convert(deployment.config_snapshot, EnvironmentConfig)
                backend = await ctx.sdk.git.backend()
                await backend.fetch.checkout(project.name, env.name, deployment.commit_before, ctx.reading())
                env.config = restored_config
                env.commit = deployment.commit_before
                OdooConf.write(
                    env_root / "config" / "odoo.conf",
                    env,
                    ModuleScan.scan_environment(env_root),
                    ctx.sdk.config.pgdog.default_pool_size,
                )
                await EnvironmentRepository.update_git(
                    env_id,
                    branch=deployment.branch,
                    commit=deployment.commit_before,
                )
                await EnvironmentRepository.update_config(env_id, restored_config)

            await ctx.progress("Starting container", 85)
            await ctx.sdk.environments.start_container(env)

            await DeploymentRepository.update_status(deployment.id, DeploymentState.ROLLED_BACK)
            dropped_backup_ids = await DeploymentRepository.drop_after_revision(env_id, args.revision)
            project = await ctx.sdk.projects.get_by_id(env.project_id)
            for backup_id in dropped_backup_ids:
                backup = await BackupRepository.get(backup_id)
                if backup is None:
                    continue
                # Through the service, not straight to mark_dropped: marking the row
                # without removing the file leaves bytes that stay on the disk and stop
                # being counted, because usage only adds up what is still completed.
                await ctx.sdk.backups.drop(backup, project.name)

            await EnvironmentRepository.update_runtime_state(env_id, EnvironmentState.RUNNING)
            return {"revision": args.revision, "commit": deployment.commit_before}
        except Exception:
            await EnvironmentRepository.update_runtime_state(env_id, EnvironmentState.FAILED)
            raise

    @staticmethod
    async def backup_of(deployment: EnvironmentDeployment) -> Backup | None:
        if deployment.status not in (DeploymentState.SUCCESS, DeploymentState.ROLLED_BACK):
            raise RollbackRefusedError("only a revision that deployed can be gone back to")
        if deployment.backup_id is None:
            return None
        backup = await BackupRepository.get(deployment.backup_id)
        if backup is None or backup.status is not BackupState.COMPLETED:
            raise RollbackRefusedError("the backup taken before that revision is gone")
        return backup


class QueryDeployments:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, QueryDeploymentsArgs)
        deployments = await DeploymentRepository.list_for_environment(UUID(args.environment_id))
        listed = [msgspec.convert(dep, ListedDeployment, from_attributes=True) for dep in deployments]
        return msgspec.to_builtins(DeploymentsReply(listed))
