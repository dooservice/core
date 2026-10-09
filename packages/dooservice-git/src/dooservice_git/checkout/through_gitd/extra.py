"""The repositories the platform adds beside the customer's code, kept through gitd.

Each is a workspace of its own, read with the account's token or with nothing. One that
cannot be read any more is reported and left as it was: an expired credential should not
take away the modules an environment was running yesterday.
"""

from __future__ import annotations

from pathlib import Path
import shutil

from ...errors import GitdFailure
from ...repo import Repo
from ..extra import ExtraAddon, ExtraAddonResult
from ..layout import Layout
from .credentials import GitdCredentials
from .workspaces import GitdWorkspaces


class GitdExtraAddons:
    def __init__(self, layout: Layout, workspaces: GitdWorkspaces) -> None:
        self.layout = layout
        self.workspaces = workspaces

    async def sync(
        self,
        project_name: str,
        env_name: str,
        wanted: list[ExtraAddon],
        token: str = "",
        only_url: str = "",
    ) -> list[ExtraAddonResult]:
        root = self.layout.extra_dir(project_name, env_name)
        root.mkdir(parents=True, exist_ok=True)
        if only_url:
            wanted = [addon for addon in wanted if Repo.same(addon.url, only_url)]
        else:
            keep = {addon.directory for addon in wanted}
            for entry in root.iterdir():
                if entry.is_dir() and entry.name not in keep:
                    await self.remove(entry)
        return [await self.bring_in(root, addon, token) for addon in wanted]

    async def remove(self, path: Path) -> None:
        """A copy gitd made is removed by gitd, so its pool knows; any other, from here."""
        try:
            await self.workspaces.remove(path)
        except GitdFailure as failure:
            if failure.reason != "REASON_PATH_REFUSED":
                raise
            shutil.rmtree(path, ignore_errors=True)

    async def bring_in(self, root: Path, addon: ExtraAddon, token: str) -> ExtraAddonResult:
        try:
            result = await self.workspaces.prepare(
                addon.url, root / addon.directory, addon.branch, False, GitdCredentials.token_only(token)
            )
        except GitdFailure as failure:
            return ExtraAddonResult(addon.url, ok=False, detail=failure.said)
        return ExtraAddonResult(addon.url, ok=True, commit=result.commit[:12])
