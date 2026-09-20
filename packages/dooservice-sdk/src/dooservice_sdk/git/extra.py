"""The repositories the platform checks out beside the customer's code.

They are not submodules, and that is the point: adding one writes nothing into the
customer's repository, which may not even be theirs to commit to.

They live in a directory of their own, mounted apart from the customer's repository:
`/mnt/extra-addons` inside the environment, one folder per repository. Their working copy
is never written to and never has to be told to ignore anything of ours.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import shutil
from typing import TYPE_CHECKING

import msgspec
import pygit2

from . import repos
from .addons import module_names

if TYPE_CHECKING:
    from .service import GitService

log = logging.getLogger(__name__)

class ExtraAddon(msgspec.Struct):
    url: str
    branch: str = ""
    key_path: Path | None = None

    @property
    def directory(self) -> str:
        return repos.repo_folder(self.url)


class ExtraAddonResult(msgspec.Struct):
    url: str
    ok: bool
    commit: str = ""
    modules: list[str] = msgspec.field(default_factory=list)
    detail: str = ""


class ExtraAddons:
    def __init__(self, git: GitService) -> None:
        self.git = git

    async def sync(
        self, project_name: str, env_name: str, wanted: list[ExtraAddon], token: str = ""
    ) -> list[ExtraAddonResult]:
        """Bring every added repository to the tip of its branch, and say what it offers.

        One at a time and independently: a repository nobody can read any more is reported
        while the rest are still updated, because one expired credential should not leave
        an environment without the modules it was running yesterday.
        """
        root = self.git.extra_dir(project_name, env_name)
        root.mkdir(parents=True, exist_ok=True)
        keep = {addon.directory for addon in wanted}
        for entry in root.iterdir():
            if entry.is_dir() and entry.name not in keep:
                shutil.rmtree(entry, ignore_errors=True)

        keys = self.git.load_submodule_keys(project_name)
        return [
            await asyncio.to_thread(self.checkout, root / addon.directory, addon, keys, token)
            for addon in wanted
        ]

    def checkout(
        self, target: Path, addon: ExtraAddon, keys: dict[str, Path], token: str = ""
    ) -> ExtraAddonResult:
        """Cloned when it is not there, reset onto the remote when it is.

        Nobody edits this working copy, so there is nothing to merge.
        """
        if not self.git.may_fetch(addon.url):
            return ExtraAddonResult(addon.url, ok=False, detail=repos.UNREADABLE_ADDRESS)
        key = addon.key_path or keys.get(addon.url)
        callbacks = repos.credentials(key, "" if key else token)
        try:
            repository = self.bring_in(target, addon, callbacks)
        except (pygit2.GitError, KeyError, ValueError) as error:
            shutil.rmtree(target, ignore_errors=True)
            return ExtraAddonResult(addon.url, ok=False, detail=repos.reason(error))
        return ExtraAddonResult(
            addon.url, ok=True, commit=str(repository.head.target)[:12], modules=module_names(target)
        )

    def bring_in(
        self, target: Path, addon: ExtraAddon, callbacks: pygit2.RemoteCallbacks | None
    ) -> pygit2.Repository:
        if not (target / ".git").exists():
            return pygit2.clone_repository(
                addon.url, str(target), callbacks=callbacks, depth=self.git.depth,
                checkout_branch=addon.branch or None,
            )
        repository = pygit2.Repository(str(target))
        branch = addon.branch or repository.head.shorthand
        repository.remotes["origin"].fetch([branch], callbacks=callbacks, depth=self.git.depth)
        repository.reset(
            repository.references[f"refs/remotes/origin/{branch}"].peel(pygit2.Commit).id,
            pygit2.GIT_RESET_HARD,
        )
        return repository
