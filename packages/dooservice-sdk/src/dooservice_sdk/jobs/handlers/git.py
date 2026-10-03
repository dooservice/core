from __future__ import annotations

import logging
from pathlib import Path
import uuid
from uuid import UUID

from dooservice_git import Repo
from dooservice_git.checkout import ExtraAddon, probe
from dooservice_git.errors import UnreadableAddressError
import msgspec
import pygit2

from dooservice_db_agent import DeploymentRepository, EnvironmentRepository, ProjectRepository
from dooservice_models import BackupSource, BackupType, DeploymentStatus, EnvironmentDeployment
from dooservice_protocol import (
    GitPullArgs,
    ProjectKeySetupArgs,
    RepoProbeArgs,
    SubmoduleKeyDeleteArgs,
    SubmoduleKeySetupArgs,
    SubmoduleSyncArgs,
)

from ...environments import modules as addons, odoo_conf
from ...sealing import Sealing
from ..context import JobContext

log = logging.getLogger(__name__)

#: One screen's worth. A list longer than this is a mistake or an attempt to use the
#: customer's server as a scanner, and neither deserves the minutes it would take.
MAX_PROBES = 40


class ProjectKeySetup:
    async def run(self, ctx: JobContext) -> dict:
        args   = msgspec.convert(ctx.args, ProjectKeySetupArgs)
        result = ctx.sdk.git.keys.for_project(args.project_name)
        return {"public_key": result["public_key"]}


class SubmoduleKeySetup:
    async def run(self, ctx: JobContext) -> dict:
        args   = msgspec.convert(ctx.args, SubmoduleKeySetupArgs)
        named  = Repo.of(args.repo_url)
        if named is None:
            raise UnreadableAddressError(args.repo_url)
        result = ctx.sdk.git.keys.for_repo(args.project_name, named)
        return {"public_key": result["public_key"]}


class SubmoduleKeyDelete:
    async def run(self, ctx: JobContext) -> dict:
        args  = msgspec.convert(ctx.args, SubmoduleKeyDeleteArgs)
        named = Repo.of(args.repo_url)
        if named is not None:
            ctx.sdk.git.keys.forget(args.project_name, named)
        return {"deleted": True}


class SubmoduleSync:
    async def run(self, ctx: JobContext) -> dict:
        async with ctx.changing_code(ctx.args["environment_id"]):
            return await self.perform(ctx)

    async def perform(self, ctx: JobContext) -> dict:
        args    = msgspec.convert(ctx.args, SubmoduleSyncArgs)
        env     = await EnvironmentRepository.get(UUID(args.environment_id))
        project = await ProjectRepository.get_by_id(env.project_id)

        token = Sealing(ctx.sdk.config.data_dir).open(args.sealed_token)

        addons_tree = pygit2.Repository(str(ctx.sdk.git.where.addons_dir(project.name, env.name)))

        if args.fetch_repository:
            # A submodule is declared in a commit, and until that commit is here this
            # copy's `.gitmodules` does not mention it: there would be nothing to fetch.
            await ctx.progress("Bringing the project's repository up to date", 0)
            await ctx.sdk.git.fetch.only_the_branch(project.name, env.name, env.branch or "")

        await ctx.progress("Synchronizing submodules", 20)
        pending = await ctx.sdk.git.submodules.update(addons_tree, project.name, Repo.of(args.only_url))

        await ctx.progress("Checking out the addons added here", 40)
        extra = await ctx.sdk.git.extra.sync(
            project.name,
            env.name,
            [ExtraAddon(one.url, one.branch, one.slug) for one in args.extra],
            token,
            args.only_url,
        )

        await ctx.progress("Updating Odoo config", 70)
        env_root = ctx.sdk.config.projects_dir / project.name / env.name
        odoo_conf.write(
            env_root / "config" / "odoo.conf",
            env,
            addons.scan_both(env_root),
            ctx.sdk.config.pgdog.default_pool_size,
        )

        await ctx.progress("Restarting container", 85)
        if env.container_id:
            await ctx.sdk.docker.restart_container(env.container_id)
        return {
            "pending_submodules": pending,
            "submodules": ctx.sdk.git.submodules.describe(project.name, env.name),
            "extra": [
                {"url": one.url, "ok": one.ok, "commit": one.commit, "detail": one.detail}
                for one in extra
            ],
        }


class RepoProbeJob:
    """Whether this server can read these repositories, asked of the repositories.

    It is the answer that decides what the addons screen shows and what it asks for, so
    it is deliberately cheap: no clone, no checkout, one `ls-remote` per repository.
    """

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, RepoProbeArgs)
        token = Sealing(ctx.sdk.config.data_dir).open(args.sealed_token)
        found = []
        for url in args.urls[:MAX_PROBES]:
            keys = self.keys_for(ctx, args.project_name, url)
            answer = await probe(url, keys=keys, token=token)
            # One line per question, because from outside this is one word on a screen:
            # which project the keys were looked up under, which ones were there, and what
            # the server answered. Without it, "denied" and "I found no key at all" read
            # the same.
            log.info(
                "repo.probe %s (proyecto %r) claves=%s -> %s %s",
                url,
                args.project_name,
                [str(key) for key in keys if key.exists()],
                answer.access,
                answer.detail,
            )
            found.append(answer)
        return {
            "probes": [
                {
                    "url": one.url,
                    "access": str(one.access),
                    "detail": one.detail,
                    "branches": one.branches,
                    "head": one.head,
                }
                for one in found
            ]
        }

    @staticmethod
    def keys_for(ctx: JobContext, project_name: str, url: str) -> list[Path]:
        """The same keys a checkout would try, in the same order.

        Its own key and then the project's, because a submodule can have a key of its own
        and still be read with the project's — which is the case whenever the project's is
        the one that was pasted into GitHub. Asking with only the first one reported
        "denied" for repositories that clone every day.

        Only for an SSH address: over HTTPS a key is not a credential at all.

        The repository's own key is asked of `Keys`, which finds it under either naming —
        by repository, and by the hashed address the older agents wrote. Building the path
        here instead went looking only for the new name, so every key issued before the
        change was invisible: a repository that clones every day reported "waiting for a
        key" with its key authorized in GitHub since May.
        """
        named = Repo.of(url)
        if not project_name or named is None or not url.startswith("git@"):
            return []
        own = ctx.sdk.git.keys.of_project(project_name).get(named)
        return [path for path in (own, ctx.sdk.git.where.project_key_path(project_name)) if path]


class GitPull:
    async def run(self, ctx: JobContext) -> dict:
        async with ctx.changing_code(ctx.args["environment_id"]):
            return await self.perform(ctx)

    async def perform(self, ctx: JobContext) -> dict:
        args    = msgspec.convert(ctx.args, GitPullArgs)
        env_id  = UUID(args.environment_id)
        env     = await EnvironmentRepository.get(env_id)
        project = await ProjectRepository.get_by_id(env.project_id)
        branch  = args.branch or env.branch

        await ctx.progress("Creating pre-deploy backup", 0)
        commit_short = (env.commit or "")[:7] or "—"
        backup = await ctx.sdk.backups.create(
            env, project.name,
            backup_type=BackupType.DATABASE,
            description=f"pre-deploy · {branch or '?'} @ {commit_short}",
            source=BackupSource.PRE_DEPLOY,
        )

        revision   = await DeploymentRepository.next_revision(env_id)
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
            status=DeploymentStatus.SUCCESS,
        )
        await DeploymentRepository.save(deployment)

        try:
            await ctx.progress("Pulling latest changes", 20)
            result     = await ctx.sdk.git.fetch.pull(project.name, env.name, branch=branch)
            new_commit = result.commit

            await ctx.progress("Updating Odoo config", 65)
            env_root  = ctx.sdk.config.projects_dir / project.name / env.name
            new_paths = addons.scan_both(env_root)
            old_paths = odoo_conf.read_addons_path(env_root / "config" / "odoo.conf")
            odoo_conf.write(
                env_root / "config" / "odoo.conf", env, new_paths, ctx.sdk.config.pgdog.default_pool_size
            )

            await ctx.progress("Restarting container", 85)
            if env.container_id:
                await ctx.sdk.docker.restart_container(env.container_id)

            await EnvironmentRepository.update_git(env_id, branch=branch, commit=new_commit)
            await DeploymentRepository.update_status(
                deployment.id, DeploymentStatus.SUCCESS, commit_after=new_commit,
            )
            await DeploymentRepository.drop_previous(env_id, revision)
            return {
                "commit": new_commit,
                "addons_changed": new_paths != old_paths,
                "deployment_id": str(deployment.id),
                "revision": revision,
                "pending_submodules": result.pending_submodules,
            }

        except Exception:
            await DeploymentRepository.update_status(deployment.id, DeploymentStatus.FAILED)
            raise
