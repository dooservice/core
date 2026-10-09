"""The repositories the customer's own repository declares, and how they are checked out.

A submodule is theirs: it lives in their `.gitmodules`, it is pinned to a commit by their
history, and nothing here writes to it.

Bringing one in is left to git itself, and not to libgit2, for a reason this codebase has
learned twice: `--depth 1` on a submodule means the commit the superproject pinned, and
libgit2 reads it as the tip of a branch — so a pinned commit that is not the tip comes
back as `object not found`. It was git here until everything moved to libgit2 to keep
credentials out of the command line. That reason was a real one for tokens and never
applied here, because what a submodule carries is the *path* of a key, not the key.

Git runs as root, on a tree a console may have written, so everything that could run
something or reach somewhere is switched off on the command line — where the repository
being checked out cannot turn it back on. That is also what stops a `.gitmodules`
pointing at `file://` or `ext::`: git refuses the transport outright.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import subprocess

import pygit2

from ..repo import Repo
from .keys import Keys
from .layout import Layout

log = logging.getLogger(__name__)

#: Set on the command line so the repository being checked out cannot override any of it.
HARDENED = (
    "-c", "core.hooksPath=/dev/null",
    "-c", "core.fsmonitor=false",
    "-c", "protocol.allow=never",
    "-c", "protocol.file.allow=never",
    "-c", "protocol.ext.allow=never",
    "-c", "protocol.ssh.allow=always",
    "-c", "protocol.https.allow=always",
)


class Submodules:
    def __init__(self, where: Layout, keys: Keys, local: bool = False) -> None:
        self.where = where
        self.keys = keys
        #: Whether a submodule may point at this disk. False everywhere but in the tests,
        #: where the repository being checked out is served from a temporary directory.
        self.local = local
        #: One commit is all an environment needs, and a repository served from this disk
        #: refuses a shallow fetch.
        self.depth = 0 if local else 1

    async def update(
        self, repo: pygit2.Repository, project_name: str, only: Repo | None = None
    ) -> list[str]:
        """Check out every submodule, or one. What comes back is the ones nobody could read.

        The key is the one issued for that repository, or the project's own when it has
        none — which is the case whenever the project's key is the one that was pasted
        into GitHub.
        """
        keys = self.keys.of_project(project_name)
        pending: list[str] = []

        for submodule in repo.submodules:
            url = submodule.url or ""
            named = Repo.of(url)
            if not submodule.path or not self.fetchable(url) or (only is not None and named != only):
                continue
            key = keys.get(named, self.where.project_key_path(project_name)) if named else None
            try:
                await asyncio.to_thread(self.bring_in, repo.workdir, submodule.path, key)
            except subprocess.CalledProcessError as error:
                log.warning("submodule %s not fetched for %s: %s", url, project_name, error.stderr.strip())
                pending.append(named.https if named else url)
        return pending

    async def sync(self, project_name: str, env_name: str, only: Repo | None = None, token: str = "") -> list[str]:
        """Every submodule of an environment's copy, or one, the way `GitdSubmodules` is asked.

        `token` is gitd's business: here each submodule is read with its key.
        """
        repo = pygit2.Repository(str(self.where.addons_dir(project_name, env_name)))
        return await self.update(repo, project_name, only)

    def fetchable(self, url: str) -> bool:
        return Repo.of(url) is not None or (self.local and url.startswith("file://"))

    def bring_in(self, workdir: str, path: str, key: Path | None) -> None:
        """Check out one submodule at the commit the superproject pinned."""
        ssh = ["-c", f"core.sshCommand=ssh -i {key} -o IdentitiesOnly=yes -o StrictHostKeyChecking=no"] if key else []
        served_here = ["-c", "protocol.file.allow=always"] if self.local else []
        subprocess.run(
            [
                "git", "-C", workdir, *ssh, *HARDENED, *served_here,
                "submodule", "update", "--init",
                *(("--depth", str(self.depth)) if self.depth else ()),
                "--", path,
            ],
            check=True, capture_output=True, text=True,
        )

    async def describe(self, project_name: str, env_name: str) -> list[dict]:
        """What each submodule is on disk right now: its commit and whether it is there.

        Read from the working copy rather than from the network, so it costs nothing and
        says what this environment is actually running — which is what somebody opening
        the addons screen is asking.
        """
        repository = self.where.addons_dir(project_name, env_name)
        if not (repository / ".git").exists():
            return []
        repo = pygit2.Repository(str(repository))
        return [
            {
                "url": submodule.url,
                "path": submodule.path,
                "checked_out": (repository / submodule.path / ".git").exists(),
                "commit": commit_of(repository / submodule.path),
            }
            for submodule in repo.submodules
            if submodule.url and submodule.path
        ]


def commit_of(path: Path) -> str:
    try:
        return str(pygit2.Repository(str(path)).head.target)[:12]
    except (pygit2.GitError, KeyError, ValueError):
        return ""
