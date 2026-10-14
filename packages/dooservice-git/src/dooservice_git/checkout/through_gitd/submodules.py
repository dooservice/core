"""The submodules the customer's repository declares, brought in through gitd."""

from __future__ import annotations

from ...gitmodules import GitModules
from ...repo import Repo
from ..layout import Layout
from .credentials import KEYS_ONLY, GitdCredentials, Reading
from .fetch import PendingSubmodules
from .workspaces import GitdWorkspaces


class GitdSubmodules:
    def __init__(self, layout: Layout, credentials: GitdCredentials, workspaces: GitdWorkspaces) -> None:
        self.layout = layout
        self.credentials = credentials
        self.workspaces = workspaces

    async def sync(
        self, project_name: str, env_name: str, only: Repo | None = None, reading: Reading = KEYS_ONLY
    ) -> list[str]:
        """Every submodule, or one; what comes back is the ones nobody could read."""
        result = await self.workspaces.submodules(
            self.layout.addons_dir(project_name, env_name),
            only.https if only else "",
            self.credentials.of_project(project_name, reading),
        )
        return PendingSubmodules.pending_of(result.pending_submodules)

    async def describe(self, project_name: str, env_name: str) -> list[dict]:
        """What each submodule is on disk right now, without the network.

        With the branch its `.gitmodules` declares, read off the same working copy: what
        the environment loads and what the screen says it loads are one answer.
        """
        path = self.layout.addons_dir(project_name, env_name)
        if not (path / ".git").exists():
            return []
        gitmodules = path / ".gitmodules"
        declared = GitModules.read(gitmodules.read_text()) if gitmodules.is_file() else []
        branches = {one.path: one.branch for one in declared}
        described = await self.workspaces.describe(path)
        return [
            {
                "url": one.url,
                "path": one.path,
                "branch": branches.get(one.path, ""),
                "checked_out": one.checked_out,
                "commit": one.commit[:12],
            }
            for one in described.submodules
        ]
