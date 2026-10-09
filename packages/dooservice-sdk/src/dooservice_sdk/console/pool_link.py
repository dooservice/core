"""A working copy's link to its gitd pool, written again from what the agent knows.

What a console leaves in `.git` is not believed, so the link is not kept but rebuilt: the
repository is the one the agent says the copy is of, its pool is where gitd keeps that
repository, and where the history stops is what the pool's own `shallow` says. A copy
whose repository has no pool here is left without one, as before gitd.
"""

from __future__ import annotations

from pathlib import Path
import shutil

from dooservice_git import Repo
from dooservice_git.checkout import Layout
from dulwich.config import ConfigFile


class PoolLink:
    def __init__(self, layout: Layout) -> None:
        self.layout = layout

    def restore(self, git_dir: Path, remote_url: str | None) -> None:
        repo = Repo.of(remote_url or "")
        if repo is None:
            return
        pool = self.layout.pool_of(repo)
        if not (pool / "objects").is_dir():
            return
        (git_dir / "objects" / "info").mkdir(parents=True, exist_ok=True)
        (git_dir / "objects" / "info" / "alternates").write_text(f"{pool / 'objects'}\n")
        shallow = git_dir / "shallow"
        shallow.unlink(missing_ok=True)
        if (pool / "shallow").is_file():
            shutil.copyfile(pool / "shallow", shallow)
        config = ConfigFile.from_path(str(git_dir / "config"))
        config.set(("gitd",), "url", repo.https)
        config.set(("gitd",), "pool", str(pool))
        config.write_to_path(str(git_dir / "config"))
