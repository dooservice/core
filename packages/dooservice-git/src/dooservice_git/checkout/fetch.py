"""Bringing the customer's own repository onto this disk and moving it about.

Clone, fetch and checkout, and nothing else: what their repository declares and what the
platform adds beside it are two other subjects with two other owners.

Every one of these ends by bringing the submodules in too, except `only_the_branch`,
which is the step that has to happen before `.gitmodules` even mentions a new one.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import msgspec
import pygit2

from ..errors import CommitNotFoundError, RepositoryNotReadError, UnreadableAddressError
from ..repo import Repo
from .keys import Keys
from .layout import Layout
from .submodules import Submodules


class Fetched(msgspec.Struct):
    """Where the repository ended up, and what could not be brought in with it.

    `pending_submodules` is named after what it is called on the wire, because that is
    what the job's result carries, what the orchestrator reads and what a screen shows.
    It was briefly `pending` here, and the handlers went on asking for the long name: the
    pull stopped working the moment that version reached a server.
    """

    commit:             str
    pending_submodules: list[str] = msgspec.field(default_factory=list)


class Fetch:
    def __init__(self, layout: Layout, keys: Keys, submodules: Submodules, accept_local: bool = False) -> None:
        self.layout = layout
        self.keys = keys
        self.submodules = submodules
        self.accept_local = accept_local

    def may_fetch(self, url: str) -> bool:
        """Whether this address is one the platform will fetch."""
        return Repo.of(url) is not None or (self.accept_local and url.startswith("file://"))

    async def clone(self, project_name: str, env_name: str, repo_url: str, branch: str, token: str = "") -> Fetched:
        """`token` is gitd's business: here the project's key is all there is."""
        if not self.may_fetch(repo_url):
            raise UnreadableAddressError(repo_url)
        try:
            repo = await asyncio.to_thread(
                pygit2.clone_repository,
                repo_url,
                str(self.layout.addons_dir(project_name, env_name)),
                checkout_branch=branch or None,
                callbacks=self.keys.callbacks(project_name),
            )
        except pygit2.GitError as error:
            raise RepositoryNotReadError(
                repo_url, str(self.layout.project_key_path(project_name)), str(error)
            ) from error
        return Fetched(str(repo.head.target), await self.submodules.update(repo, project_name))

    async def pull(self, project_name: str, env_name: str, branch: str = "", token: str = "") -> Fetched:
        commit = await self.only_the_branch(project_name, env_name, branch)
        repo = self.opened(project_name, env_name)
        return Fetched(commit, await self.submodules.update(repo, project_name))

    async def only_the_branch(self, project_name: str, env_name: str, branch: str = "", token: str = "") -> str:
        """Move the project's copy to the tip of its branch, leaving submodules alone.

        What is needed right after declaring one: the commit that declares it has to be
        here before `.gitmodules` mentions it. Fetching the submodules is the next step,
        and that is where all-or-one is decided.
        """
        repo = self.opened(project_name, env_name)
        branch = branch or repo.head.shorthand
        try:
            await asyncio.to_thread(
                repo.remotes["origin"].fetch, [branch], callbacks=self.keys.callbacks(project_name)
            )
        except pygit2.GitError as error:
            raise RepositoryNotReadError(
                repo.remotes["origin"].url or "",
                str(self.layout.project_key_path(project_name)),
                str(error),
            ) from error
        remote_commit = repo.references[f"refs/remotes/origin/{branch}"].peel(pygit2.Commit)
        repo.reset(remote_commit.id, pygit2.enums.ResetMode.HARD)
        return str(remote_commit.id)

    async def checkout(self, project_name: str, env_name: str, commit_sha: str, token: str = "") -> None:
        repo = self.opened(project_name, env_name)
        target = repo.get(commit_sha)
        if target is None:
            raise CommitNotFoundError(commit_sha)
        repo.reset(target.id, pygit2.enums.ResetMode.HARD)
        await self.submodules.update(repo, project_name)

    def opened(self, project_name: str, env_name: str) -> pygit2.Repository:
        return pygit2.Repository(str(self.layout.addons_dir(project_name, env_name)))

    def working_copy(self, project_name: str, env_name: str) -> Path:
        return self.layout.addons_dir(project_name, env_name)
