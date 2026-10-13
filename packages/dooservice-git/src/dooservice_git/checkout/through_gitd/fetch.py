"""The customer's own repository, cloned and moved about through gitd.

A failure to read names the repository and the key it was read with. Any other failure
names the repository it was about and what git said, as gitd reported it: blaming the
key for a submodule git could not fetch sends whoever reads it to the wrong place.
"""

from __future__ import annotations

import msgspec

from ...errors import CommitNotFoundError, GitdFailure, GitError, RepositoryNotReadError
from ...repo import Repo
from ..layout import Layout
from .credentials import KEYS_ONLY, GitdCredentials, Reading
from .workspaces import GitdWorkspaces

ACCESS_REASONS = frozenset({"REASON_AUTH_REQUIRED", "REASON_AUTH_REFUSED", "REASON_NOT_FOUND"})


class Fetched(msgspec.Struct):
    """Where the repository ended up, and what could not be brought in with it.

    `pending_submodules` is named after what it is called on the wire, because that is
    what the job's result carries, what the orchestrator reads and what a screen shows.
    """

    commit:             str
    pending_submodules: list[str] = msgspec.field(default_factory=list)


class GitdFetch:
    def __init__(self, layout: Layout, credentials: GitdCredentials, workspaces: GitdWorkspaces) -> None:
        self.layout = layout
        self.credentials = credentials
        self.workspaces = workspaces

    async def clone(
        self, project_name: str, env_name: str, repo_url: str, branch: str, reading: Reading = KEYS_ONLY
    ) -> Fetched:
        try:
            result = await self.workspaces.prepare(
                repo_url,
                self.layout.addons_dir(project_name, env_name),
                branch,
                submodules=True,
                credentials=self.credentials.of_project(project_name, reading),
                full_history=True,
            )
        except GitdFailure as failure:
            raise self.not_read(project_name, repo_url, failure) from failure
        return Fetched(result.commit, pending_of(result.pending_submodules))

    async def pull(self, project_name: str, env_name: str, branch: str = "", reading: Reading = KEYS_ONLY) -> Fetched:
        return await self.update(project_name, env_name, branch, reading, submodules=True)

    async def only_the_branch(
        self, project_name: str, env_name: str, branch: str = "", reading: Reading = KEYS_ONLY
    ) -> str:
        return (await self.update(project_name, env_name, branch, reading, submodules=False)).commit

    async def update(
        self, project_name: str, env_name: str, branch: str, reading: Reading, submodules: bool
    ) -> Fetched:
        path = self.layout.addons_dir(project_name, env_name)
        try:
            result = await self.workspaces.update(
                path, branch, submodules, self.credentials.of_project(project_name, reading)
            )
        except GitdFailure as failure:
            raise self.not_read(project_name, failure.repository or str(path), failure) from failure
        return Fetched(result.commit, pending_of(result.pending_submodules))

    async def checkout(self, project_name: str, env_name: str, commit_sha: str, reading: Reading = KEYS_ONLY) -> None:
        path = self.layout.addons_dir(project_name, env_name)
        try:
            await self.workspaces.checkout(path, commit_sha, self.credentials.of_project(project_name, reading))
        except GitdFailure as failure:
            if failure.reason == "REASON_NOT_FOUND":
                raise CommitNotFoundError(commit_sha) from failure
            raise

    def not_read(self, project_name: str, url: str, failure: GitdFailure) -> GitError:
        if failure.reason not in ACCESS_REASONS:
            return failure
        return RepositoryNotReadError(url, str(self.layout.project_key_path(project_name)), failure.said)


def pending_of(pending: list) -> list[str]:
    """The pending submodules as the job's result names them: by canonical address."""
    return [named.https if (named := Repo.of(one.url)) else one.url for one in pending]
