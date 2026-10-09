"""The customer's own repository, cloned and moved about through gitd.

The same four steps as `Fetch`, with the same answers, so a handler does not know which
one it was given. A failure to read names the repository and the key, as `Fetch`'s does.
"""

from __future__ import annotations

from ...errors import CommitNotFoundError, GitdFailure, RepositoryNotReadError
from ...repo import Repo
from ..fetch import Fetched
from ..layout import Layout
from .credentials import GitdCredentials
from .workspaces import GitdWorkspaces


class GitdFetch:
    def __init__(self, layout: Layout, credentials: GitdCredentials, workspaces: GitdWorkspaces) -> None:
        self.layout = layout
        self.credentials = credentials
        self.workspaces = workspaces

    async def clone(self, project_name: str, env_name: str, repo_url: str, branch: str, token: str = "") -> Fetched:
        try:
            result = await self.workspaces.prepare(
                repo_url,
                self.layout.addons_dir(project_name, env_name),
                branch,
                submodules=True,
                credentials=self.credentials.of_project(project_name, token),
                full_history=True,
            )
        except GitdFailure as failure:
            raise self.not_read(project_name, repo_url, failure) from failure
        return Fetched(result.commit, pending_of(result.pending_submodules))

    async def pull(self, project_name: str, env_name: str, branch: str = "", token: str = "") -> Fetched:
        return await self.update(project_name, env_name, branch, token, submodules=True)

    async def only_the_branch(self, project_name: str, env_name: str, branch: str = "", token: str = "") -> str:
        return (await self.update(project_name, env_name, branch, token, submodules=False)).commit

    async def update(self, project_name: str, env_name: str, branch: str, token: str, submodules: bool) -> Fetched:
        path = self.layout.addons_dir(project_name, env_name)
        try:
            result = await self.workspaces.update(
                path, branch, submodules, self.credentials.of_project(project_name, token)
            )
        except GitdFailure as failure:
            raise self.not_read(project_name, failure.repository or str(path), failure) from failure
        return Fetched(result.commit, pending_of(result.pending_submodules))

    async def checkout(self, project_name: str, env_name: str, commit_sha: str, token: str = "") -> None:
        path = self.layout.addons_dir(project_name, env_name)
        try:
            await self.workspaces.checkout(path, commit_sha, self.credentials.of_project(project_name, token))
        except GitdFailure as failure:
            if failure.reason == "REASON_NOT_FOUND":
                raise CommitNotFoundError(commit_sha) from failure
            raise

    def not_read(self, project_name: str, url: str, failure: GitdFailure) -> RepositoryNotReadError:
        return RepositoryNotReadError(url, str(self.layout.project_key_path(project_name)), failure.said)


def pending_of(pending: list) -> list[str]:
    """The pending submodules as the job's result names them: by canonical address."""
    return [named.https if (named := Repo.of(one.url)) else one.url for one in pending]
