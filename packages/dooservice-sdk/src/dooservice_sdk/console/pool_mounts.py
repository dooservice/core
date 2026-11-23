"""Which of gitd's pools a console may see.

Pools hold every project's repositories side by side, so mounting the folder showed each
console all of them. A console gets its own repository, those its project holds a key for,
and the ones its `.gitmodules` names only if anybody on the internet could read them
anyway: that file is the customer's to write, and naming a repository proves nothing.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from dooservice_git import Repo
from dooservice_git.checkout import Keys, Layout
from dooservice_git.gitmodules import GitModules
import httpx

from ..environments.conf_file import ConfFile
from .constants import (
    GITMODULES_DEPTH,
    GITMODULES_FILE,
    POOLS_MOST_DECLARED,
    PUBLIC_REPO_HOST,
    PUBLIC_REPO_TIMEOUT_SECONDS,
)


class PoolMounts:
    def __init__(self, layout: Layout) -> None:
        self.layout = layout

    async def of(self, project_name: str, remote_url: str | None, addons_dir: Path) -> list[str]:
        own = Repo.of(remote_url or "")
        trusted = set(Keys(self.layout).of_project(project_name)) | ({own} if own else set())
        asked = sorted(self.declared(addons_dir) - trusted, key=lambda repo: repo.slug)[:POOLS_MOST_DECLARED]
        answers = await asyncio.gather(*(self.is_public(repo) for repo in asked))
        readable = trusted | {repo for repo, public in zip(asked, answers, strict=True) if public}
        return sorted(str(pool) for pool in map(self.layout.pool_of, readable) if self.is_pool(pool))

    def is_pool(self, pool: Path) -> bool:
        return pool.is_dir() and pool.resolve().is_relative_to(self.layout.pools_dir.resolve())

    @staticmethod
    def declared(addons_dir: Path) -> set[Repo]:
        """What the `.gitmodules` files of the tree name, submodules of submodules included."""
        found: set[Repo] = set()
        for folder, subfolders, names in os.walk(addons_dir, followlinks=False):
            depth = len(Path(folder).relative_to(addons_dir).parts)
            subfolders[:] = [name for name in subfolders if name != ".git"] if depth < GITMODULES_DEPTH else []
            if GITMODULES_FILE not in names:
                continue
            try:
                content = ConfFile.text(Path(folder) / GITMODULES_FILE)
            except (OSError, UnicodeDecodeError):
                continue
            found |= {one.repo for one in GitModules.read(content) if one.repo is not None}
        return found

    @staticmethod
    async def is_public(repo: Repo) -> bool:
        """Whether it answers with no credentials. No answer counts as no."""
        if repo.host != PUBLIC_REPO_HOST:
            return False
        url = f"https://{repo.host}/{repo.owner}/{repo.name}.git/info/refs"
        try:
            async with httpx.AsyncClient(timeout=PUBLIC_REPO_TIMEOUT_SECONDS, follow_redirects=False) as client:
                response = await client.get(url, params={"service": "git-upload-pack"})
        except httpx.HTTPError:
            return False
        return response.status_code == httpx.codes.OK
