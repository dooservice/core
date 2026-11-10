"""Doing git on this disk: bringing a customer's code onto it and keeping it current.

All of it goes through gitd, the service that keeps one copy of each repository on the
server and the working copies that borrow from it. There is no second way: a server whose
gitd does not answer says so, rather than doing the same work differently.

`Git` is the whole of it in one object, because everything here shares one answer to
where things live on disk.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import time
from typing import ClassVar

from ..errors import GitdUnavailableError, GitError
from ..gitd import GitdClient
from ..gitd.answers import DiffResponse, InfoResponse, ProbeResponse, PublishResponse, RetireResponse, WorkspaceResult
from ..gitd.requests import DiffRequest, InfoRequest, PathRequest, PullRequestOptions, RetireRequest
from .keys import Keys
from .layout import Layout
from .through_gitd.credentials import GitdCredentials, Reading
from .through_gitd.fetch import Fetched, GitdFetch
from .through_gitd.probe import GitdProbe
from .through_gitd.rules import PublishingRules
from .through_gitd.submodules import GitdSubmodules
from .through_gitd.workspaces import GitdWorkspaces

__all__ = ["Fetched", "Git", "GitBackend", "Keys", "Layout", "Reading"]


@dataclass(frozen=True, slots=True)
class GitBackend:
    """What a handler does with git: the project's repository, and its submodules."""

    fetch: GitdFetch
    submodules: GitdSubmodules


class Git:
    """Everything this server does with git, for one directory of projects.

    Whether gitd answers is remembered for a minute: asking before every operation would
    put a round trip in front of each one for an answer that does not change from one to
    the next.
    """

    answered: ClassVar[dict[str, float]] = {}
    remembered_for: ClassVar[float] = 60.0

    def __init__(self, projects_dir: Path, gitd_socket: Path) -> None:
        self.where = Layout(projects_dir)
        self.keys = Keys(self.where)
        self.client = GitdClient(gitd_socket)
        self.workspaces = GitdWorkspaces(self.client)
        self.credentials = GitdCredentials(self.where, self.keys)
        self.probe = GitdProbe(self.client)

    async def backend(self) -> GitBackend:
        await self.ready()
        return GitBackend(
            fetch=GitdFetch(self.where, self.credentials, self.workspaces),
            submodules=GitdSubmodules(self.where, self.credentials, self.workspaces),
        )

    async def publish(
        self, project_name: str, env_name: str, branch: str, token: str, pull_request: PullRequestOptions
    ) -> PublishResponse:
        """Push what was committed in an environment's copy to its branch, and open or update
        its pull requests.

        gitd pushes from its pool with the token and never from the copy a console wrote,
        after checking every commit against the platform's rules. The branch may exist from
        an earlier publish of the same session: it only moves forward.
        """
        await self.ready()
        await PublishingRules(self.client).apply()
        return await self.workspaces.publish(
            self.where.addons_dir(project_name, env_name), branch, GitdCredentials.token_only(token), pull_request
        )

    async def open_workspace(
        self, project_name: str, workspace_id: str, url: str, branch: str, new_branch: str, reading: Reading
    ) -> WorkspaceResult:
        """A workspace of the project's repository, apart from every environment, on a branch
        of its own made at `branch` (gitd 0.15)."""
        await self.ready()
        path = self.where.workspace_dir(project_name, workspace_id)
        credentials = self.credentials.of_project(project_name, reading)
        return await self.workspaces.prepare(
            url, path, branch, True, credentials, full_history=True, new_branch=new_branch
        )

    async def workspace_diff(self, path: Path, max_bytes: int) -> DiffResponse:
        await self.ready()
        return await self.client.call(
            "WorkspaceService/Diff", DiffRequest(path=str(path), max_bytes=max_bytes), DiffResponse
        )

    async def publish_workspace(
        self, path: Path, branch: str, token: str, pull_request: PullRequestOptions
    ) -> PublishResponse:
        """Push what was committed in a workspace to `branch` and open its pull requests, with
        the same rules as an environment's copy."""
        await self.ready()
        await PublishingRules(self.client).apply()
        return await self.workspaces.publish(path, branch, GitdCredentials.token_only(token), pull_request)

    async def remove_workspace(self, path: Path) -> None:
        await self.ready()
        await self.client.call("WorkspaceService/Remove", PathRequest(path=str(path)), dict)

    async def branches(self, project_name: str, url: str, reading: Reading) -> ProbeResponse:
        """The branches of one repository, read with what a checkout of this project would use."""
        await self.ready()
        return await self.probe(url, self.credentials.of_project(project_name, reading))

    async def free_space(self, unused_days: int) -> RetireResponse:
        """Remove now the copies of repositories no environment uses and nothing has used for
        `unused_days`, as gitd does by itself after a month."""
        await self.ready()
        return await self.client.call(
            "ServerService/Retire", RetireRequest(unused_for_seconds=unused_days * 86400), RetireResponse, timeout=600
        )

    async def ready(self) -> None:
        """gitd answers, or the operation stops here and says so."""
        key = str(self.client.socket)
        if time.monotonic() - self.answered.get(key, 0.0) < self.remembered_for:
            return
        try:
            await self.client.call("ServerService/Info", InfoRequest(), InfoResponse, timeout=3)
        except GitError as error:
            raise GitdUnavailableError(key, "this server's git goes through gitd, and it does not answer") from error
        self.answered[key] = time.monotonic()
