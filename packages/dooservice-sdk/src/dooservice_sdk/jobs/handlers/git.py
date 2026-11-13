from __future__ import annotations

import logging
import uuid
from uuid import UUID

from dooservice_git import Repo
from dooservice_git.errors import UnreadableAddressError
import msgspec

from dooservice_db_agent import DeploymentRepository, EnvironmentRepository, ProjectRepository
from dooservice_models import DeploymentState, Environment, EnvironmentDeployment, EnvironmentMode
from dooservice_protocol import (
    FailureCode,
    GitdFreeSpaceArgs,
    GitPullArgs,
    ProjectKeySetupArgs,
    RepoBranchesArgs,
    SubmoduleKeyDeleteArgs,
    SubmoduleKeySetupArgs,
    SubmoduleSyncArgs,
)
from dooservice_sdk.environments.modules import ModuleScan
from dooservice_sdk.environments.odoo_conf import OdooConf

from ...backup.pre_deploy import PreDeployBackup
from ...errors import DeployRolledBackError
from ...usage.answers import OdooAnswers
from ...usage.constants import DEPLOY_ANSWER_SECONDS
from ..constants import GIT_REFUSALS
from ..context import JobContext

log = logging.getLogger(__name__)


class ProjectKeySetup:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, ProjectKeySetupArgs)
        result = ctx.sdk.git.keys.for_project(args.project_name)
        return {"public_key": result["public_key"]}


class SubmoduleKeySetup:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, SubmoduleKeySetupArgs)
        named = Repo.of(args.repo_url)
        if named is None:
            raise UnreadableAddressError(args.repo_url)
        result = ctx.sdk.git.keys.for_repo(args.project_name, named)
        return {"public_key": result["public_key"]}


class SubmoduleKeyDelete:
    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, SubmoduleKeyDeleteArgs)
        named = Repo.of(args.repo_url)
        if named is not None:
            ctx.sdk.git.keys.forget(args.project_name, named)
        return {"deleted": True}


class SubmoduleSync:
    async def run(self, ctx: JobContext) -> dict:
        async with ctx.changing_code(ctx.args["environment_id"]):
            return await self.perform(ctx)

    async def perform(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, SubmoduleSyncArgs)
        env = await EnvironmentRepository.get(UUID(args.environment_id))
        project = await ProjectRepository.get_by_id(env.project_id)

        reading = ctx.reading()
        backend = await ctx.sdk.git.backend()

        if args.fetch_repository:
            await ctx.progress("Bringing the project's repository up to date", 0)
            await backend.fetch.only_the_branch(project.name, env.name, env.branch or "", reading)

        await ctx.progress("Synchronizing submodules", 30)
        pending = await backend.submodules.sync(project.name, env.name, Repo.of(args.only_url), reading)

        await ctx.progress("Updating Odoo config", 70)
        env_root = ctx.sdk.config.projects_dir / project.name / env.name
        OdooConf.write(
            env_root / "config" / "odoo.conf",
            env,
            ModuleScan.scan_environment(env_root),
            ctx.sdk.config.pgdog.default_pool_size,
        )

        await ctx.progress("Restarting container", 85)
        if env.container_id:
            await ctx.sdk.docker.restart_container(env.container_id)
        return {
            "pending_submodules": pending,
            "submodules": await backend.submodules.describe(project.name, env.name),
        }


class RepoBranches:
    """The branches of a repository, asked of the repository from this server.

    When it cannot be read, `detail` is what git said and `failure_code` names why for the panel.
    """

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, RepoBranchesArgs)
        answer = await ctx.sdk.git.branches(args.project_name, args.url, ctx.reading())
        failure = answer.failure
        return {
            "branches": answer.branches,
            "head": answer.default_branch,
            "commits": answer.commits,
            "readable": answer.access in ("ACCESS_PUBLIC", "ACCESS_REACHABLE"),
            "detail": failure.git_said if failure else "",
            "failure_code": GIT_REFUSALS.get(failure.reason, FailureCode.GIT_FAILED) if failure else "",
        }


class GitdFreeSpace:
    """Free the disk taken by copies of repositories no environment uses any more."""

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, GitdFreeSpaceArgs)
        freed = await ctx.sdk.git.free_space(args.unused_days)
        return {"retired": freed.retired, "freed_bytes": freed.freed_bytes}


class GitPull:
    async def run(self, ctx: JobContext) -> dict:
        async with ctx.changing_code(ctx.args["environment_id"]):
            return await self.perform(ctx)

    async def perform(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, GitPullArgs)
        env_id = UUID(args.environment_id)
        env = await EnvironmentRepository.get(env_id)
        project = await ProjectRepository.get_by_id(env.project_id)
        branch = args.branch or env.branch

        await ctx.progress("Creating pre-deploy backup", 0)
        backup = await PreDeployBackup(ctx.sdk.backups).take(env, project.name, branch or "")

        revision = await DeploymentRepository.next_revision(env_id)
        deployment = EnvironmentDeployment(
            id=uuid.uuid4(),
            environment_id=env_id,
            revision=revision,
            triggered_by="git.pull",
            commit_before=env.commit,
            commit_after=None,
            branch=branch,
            config_snapshot=msgspec.to_builtins(env.config),
            backup_id=backup.id,
            status=DeploymentState.SUCCESS,
        )
        await DeploymentRepository.save(deployment)

        try:
            await ctx.progress("Pulling latest changes", 20)
            backend = await ctx.sdk.git.backend()
            result = await backend.fetch.pull(project.name, env.name, branch or "", ctx.reading())
            new_commit = result.commit

            await ctx.progress("Updating Odoo config", 65)
            env_root = ctx.sdk.config.projects_dir / project.name / env.name
            new_paths = ModuleScan.scan_environment(env_root)
            old_paths = OdooConf.read_project_paths(env_root / "config" / "odoo.conf")
            OdooConf.write(env_root / "config" / "odoo.conf", env, new_paths, ctx.sdk.config.pgdog.default_pool_size)

            await ctx.progress("Restarting container", 85)
            await ctx.sdk.environment_images.restart(env)
            await self.answered(ctx, env, project.name, new_commit)

            await EnvironmentRepository.update_git(env_id, branch=branch, commit=new_commit)
            await DeploymentRepository.update_status(
                deployment.id,
                DeploymentState.SUCCESS,
                commit_after=new_commit,
            )
            await DeploymentRepository.drop_previous(env_id, revision)
            return {
                "commit": new_commit,
                "addons_changed": new_paths != old_paths,
                "deployment_id": str(deployment.id),
                "revision": revision,
                "pending_submodules": result.pending_submodules,
                "submodules": await backend.submodules.describe(project.name, env.name),
            }

        except DeployRolledBackError as rolled:
            await DeploymentRepository.update_status(deployment.id, DeploymentState.FAILED, commit_after=rolled.commit)
            raise
        except Exception:
            await DeploymentRepository.update_status(deployment.id, DeploymentState.FAILED)
            raise

    async def answered(self, ctx: JobContext, env: Environment, project_name: str, new_commit: str) -> None:
        """Production must answer on the new commit; when it does not within five minutes it
        goes back to the commit it ran, which answered, and the deployment fails saying so.
        Modules are not updated here: that stays a person's call. A development environment
        is left on the new commit, where its error is what its developer came to see."""
        previous = env.commit
        if env.mode != EnvironmentMode.PRODUCTION or not previous or previous == new_commit:
            return
        await ctx.progress("Waiting for Odoo to answer", 90)
        answers = OdooAnswers(ctx.sdk.docker)
        running = await EnvironmentRepository.get(env.id)
        if await answers.wait(running.container_id or "", DEPLOY_ANSWER_SECONDS):
            return
        await ctx.progress("Odoo did not answer: going back", 92)
        backend = await ctx.sdk.git.backend()
        await backend.fetch.checkout(project_name, env.name, previous, ctx.reading())
        env_root = ctx.sdk.config.projects_dir / project_name / env.name
        OdooConf.write(
            env_root / "config" / "odoo.conf",
            env,
            ModuleScan.scan_environment(env_root),
            ctx.sdk.config.pgdog.default_pool_size,
        )
        await ctx.sdk.environment_images.restart(running)
        raise DeployRolledBackError(new_commit, previous)
