"""The repositories the customer's own repository declares, and how they are checked out.

A submodule is theirs: it lives in their `.gitmodules`, it is pinned to a commit by their
history, and nothing here writes to it. All this does is bring each one in with the
cheapest credential that works — starting with none at all, because a public submodule
needs nothing and asking somebody to authorize a key for one is asking them to solve a
problem they do not have.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import TYPE_CHECKING

import pygit2

from . import repos
from .addons import module_names

if TYPE_CHECKING:
    from .service import GitService

log = logging.getLogger(__name__)


class Submodules:
    def __init__(self, git: GitService) -> None:
        self.git = git

    async def update(self, repo: pygit2.Repository, project_name: str, token: str = "") -> list[str]:
        """Check out every submodule. What comes back is the ones nobody could read."""
        keys = self.git.load_submodule_keys(project_name)
        pending: list[str] = []

        for submodule in repo.submodules:
            url = submodule.url or ""
            if not url:
                continue
            if not self.git.may_fetch(url):
                log.warning("submodule %s of %s is not an address we accept", url, project_name)
                pending.append(url)
                continue
            if not await self.checked_out(repo, submodule.path, self.ways_in(url, keys, project_name, token), url):
                pending.append(url)
        return pending

    def ways_in(
        self, url: str, keys: dict[str, Path], project_name: str, token: str
    ) -> list[tuple[Path | None, str]]:
        """What to try for this submodule, from the least privileged to the most.

        Nothing at all, because a public submodule needs no credential. Then the key of
        that submodule and the key of the project, each of which opens one repository.
        The account token comes last and only if it was sent: it opens everything that
        account sees, and that is not a thing to reach for first.
        """
        ways: list[tuple[Path | None, str]] = [(None, ""), (keys.get(url), "")]
        ways.append((self.git.project_key_path(project_name), ""))
        if token:
            ways.append((None, token))
        return ways

    async def checked_out(
        self, repo: pygit2.Repository, path: str, ways: list[tuple[Path | None, str]], url: str = ""
    ) -> bool:
        """Try each credential and stop at the first that brings the submodule in.

        The directory has to exist before libgit2 will populate it: a freshly cloned
        superproject has the gitlink and nothing on disk, which is the state an
        environment starts from.
        """
        Path(repo.workdir, path).mkdir(parents=True, exist_ok=True)
        for key, token in dict.fromkeys(ways):
            try:
                await asyncio.to_thread(
                    repo.submodules.update,
                    [path],
                    True,
                    repos.credentials(key, token, url),
                    self.git.depth,
                )
            except (pygit2.GitError, KeyError, TypeError, ValueError) as error:
                log.debug("submodule %s not fetched this way: %s", path, error)
                continue
            return True
        return False

    def describe(self, project_name: str, env_name: str) -> list[dict]:
        """What each submodule is on disk right now: its commit and the modules it offers.

        Read from the working copy rather than from the network, so it costs nothing and
        says what this environment is actually running — which is what somebody opening
        the addons screen is asking.
        """
        repository = self.git.addons_dir(project_name, env_name)
        if not (repository / ".git").exists():
            return []
        repo = pygit2.Repository(str(repository))
        return [
            {
                "url": submodule.url,
                "path": submodule.path,
                "checked_out": (repository / submodule.path / ".git").exists(),
                "commit": commit_of(repository / submodule.path),
                "modules": module_names(repository / submodule.path),
            }
            for submodule in repo.submodules
            if submodule.url
        ]


def commit_of(path: Path) -> str:
    try:
        return str(pygit2.Repository(str(path)).head.target)[:12]
    except (pygit2.GitError, KeyError, ValueError):
        return ""
