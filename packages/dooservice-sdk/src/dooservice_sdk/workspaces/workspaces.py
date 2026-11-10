"""An AI agent's workspace of a development environment's repository, apart from it.

gitd makes it from the repository's pool on a branch of its own, made at the environment's
branch, and publishes that branch with a pull request into the environment's branch, under
the same rules as a console's. Nothing here touches the environment: its code changes once
somebody merges, or once the branch is deployed to a copy.
"""

from __future__ import annotations

from pathlib import Path
import uuid

from dooservice_git.checkout import Git, Reading
from dooservice_git.errors import GitdFailure
from dooservice_git.gitd.requests import PullRequestOptions

from dooservice_models import Environment, EnvironmentMode, Project

from ..code.publisher import PublishedPulls
from ..code.pull_rules import PullRules
from ..code.texts import PullTexts
from ..errors import PublishFailedError, PublishNeedsTokenError, PublishNotAllowedError, WorkspaceNotFoundError
from .commits import WorkspaceCommit
from .constants import BRANCH, BRANCH_ID_LENGTH, MAX_DIFF_BYTES
from .files import WorkspaceFiles


class AgentWorkspaces:
    def __init__(self, git: Git) -> None:
        self.git = git

    def path(self, project: Project, workspace_id: str) -> Path:
        return self.git.where.workspace_dir(project.name, uuid.UUID(workspace_id).hex)

    def existing(self, project: Project, workspace_id: str) -> Path:
        path = self.path(project, workspace_id)
        if not path.is_dir():
            raise WorkspaceNotFoundError(workspace_id)
        return path

    @staticmethod
    def branch(workspace_id: str) -> str:
        return BRANCH.format(workspace=uuid.UUID(workspace_id).hex[:BRANCH_ID_LENGTH])

    async def open(self, project: Project, environment: Environment, workspace_id: str, reading: Reading) -> dict:
        if environment.mode != EnvironmentMode.DEVELOPMENT or not project.repo_full_name:
            raise PublishNotAllowedError(environment.name)
        branch = self.branch(workspace_id)
        made = await self.git.open_workspace(
            project.name,
            uuid.UUID(workspace_id).hex,
            f"git@github.com:{project.repo_full_name}.git",
            environment.branch or "",
            branch,
            reading,
        )
        return {"branch": branch, "base": environment.branch or "", "commit": made.commit}

    def files(self, project: Project, workspace_id: str) -> WorkspaceFiles:
        return WorkspaceFiles(self.existing(project, workspace_id))

    async def diff(self, project: Project, workspace_id: str) -> dict:
        answered = await self.git.workspace_diff(self.existing(project, workspace_id), MAX_DIFF_BYTES)
        return {"base": answered.base, "diff": answered.diff, "truncated": answered.truncated}

    async def publish(
        self,
        project: Project,
        environment: Environment,
        workspace_id: str,
        token: str,
        commit: tuple[str, str, str],
        pull: tuple[str, str, str, str],
    ) -> dict:
        """`commit` is the message and its author's name and email; `pull` the title, body, who
        asked and their language. The rules are checked before anything is committed."""
        if environment.mode != EnvironmentMode.DEVELOPMENT or not project.repo_full_name:
            raise PublishNotAllowedError(environment.name)
        if not token:
            raise PublishNeedsTokenError()
        title, body, requested_by, language = pull
        PullRules(language).check(title, body)
        path = self.existing(project, workspace_id)
        await WorkspaceCommit(path).everything(*commit)
        options = PullRequestOptions(
            open=True,
            title=title.strip(),
            body=PullTexts(language, environment.name).body(body, requested_by, []),
            base=environment.branch or "",
            submodules=True,
        )
        try:
            published = await self.git.publish_workspace(path, self.branch(workspace_id), token, options)
        except GitdFailure as failure:
            raise PublishFailedError(str(failure)) from failure
        result = PublishedPulls(project.repo_full_name).of(published)
        return {
            "branch": result.branch,
            "pull_requests": [
                {"repository": pull.repository, "url": pull.url, "failure": pull.failure}
                for pull in result.pull_requests
            ],
        }

    async def remove(self, project: Project, workspace_id: str) -> dict:
        path = self.path(project, workspace_id)
        if path.is_dir():
            await self.git.remove_workspace(path)
        return {"removed": True}
