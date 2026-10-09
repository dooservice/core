"""Doing git on this disk: bringing a customer's code onto it and keeping it current.

Needs libgit2, which travels inside pygit2 and therefore inside the agent's binary, so
the platform asks nothing of the server it runs on. Installed with
`dooservice-git[checkout]`; importing this from anywhere without it fails at once, which
is the point — the orchestrator understands git and never does any.

`Git` is the whole of it in one object, because everything here shares one answer to
where things live on disk. Each part is still its own subject and its own file: what a
path is, what a key is, what fetching is.
"""

from __future__ import annotations

from pathlib import Path

from ..errors import GitdUnavailableError
from ..gitd import GitdClient
from ..gitd.answers import PublishResponse
from .choice import Choice, GitBackend
from .extra import ExtraAddon, ExtraAddonResult, ExtraAddons
from .fetch import Fetch, Fetched
from .keys import Keys
from .layout import Layout
from .probe import RepoAccess, RepoProbe, probe
from .submodules import Submodules
from .through_gitd.credentials import GitdCredentials
from .through_gitd.extra import GitdExtraAddons
from .through_gitd.fetch import GitdFetch
from .through_gitd.probe import GitdProbe
from .through_gitd.submodules import GitdSubmodules
from .through_gitd.workspaces import GitdWorkspaces

__all__ = [
    "ExtraAddon",
    "ExtraAddonResult",
    "ExtraAddons",
    "Fetch",
    "Fetched",
    "Git",
    "GitBackend",
    "Keys",
    "Layout",
    "RepoAccess",
    "RepoProbe",
    "Submodules",
    "probe",
]


class Git:
    """Everything this server does with git, for one directory of projects.

    What the customer's repository declares and what the platform adds beside it are two
    different things with two different owners, so two different objects. Each exists
    twice — done here, or through gitd — and `backend` says which one this call gets.
    """

    def __init__(
        self,
        projects_dir: Path,
        accept_local: bool = False,
        gitd_socket: Path | None = None,
        backend: str = "auto",
    ) -> None:
        self.where = Layout(projects_dir)
        self.keys = Keys(self.where)
        self.submodules = Submodules(self.where, self.keys, accept_local)
        self.extra = ExtraAddons(self.where, accept_local)
        self.fetch = Fetch(self.where, self.keys, self.submodules, accept_local)
        self.local = GitBackend(self.fetch, self.submodules, self.extra, probe)
        self.choice = Choice(GitdClient(gitd_socket), backend) if gitd_socket else None

    async def publish(self, project_name: str, env_name: str, branch: str, token: str) -> PublishResponse:
        """Push what was committed in an environment's copy to a new branch.

        Only through gitd, which pushes from its pool with the token and never from the copy
        a console wrote: with nothing but the old path there is no way to publish safely,
        so there is none.
        """
        if self.choice is None or not await self.choice.gitd():
            raise GitdUnavailableError(str(self.choice.client.socket if self.choice else ""), "publishing needs gitd")
        return await GitdWorkspaces(self.choice.client).publish(
            self.where.addons_dir(project_name, env_name), branch, GitdCredentials.token_only(token)
        )

    async def backend(self) -> GitBackend:
        """gitd's side when it answers, this one otherwise."""
        if self.choice is None or not await self.choice.gitd():
            return self.local
        workspaces = GitdWorkspaces(self.choice.client)
        credentials = GitdCredentials(self.where, self.keys)
        return GitBackend(
            fetch=GitdFetch(self.where, credentials, workspaces),
            submodules=GitdSubmodules(self.where, credentials, workspaces),
            extra=GitdExtraAddons(self.where, workspaces),
            probe=GitdProbe(self.choice.client),
        )
