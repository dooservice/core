"""Lending an environment's working copy to a console, and taking it back.

The agent runs git on this directory from the host: libgit2 to deploy and the git CLI to
fetch submodules, as a user in the docker group — as good as root. A console that can
write to the working copy can also write its `.git`, and git runs whatever a
repository's config names: hooks, `core.fsmonitor`, filter drivers, `core.sshCommand`.
A line added from inside the container would run on the host at the next deploy.
`core.worktree`, a symlink or a gitfile pointing elsewhere would have the agent check
files out wherever the console chose.

Owners are no defence here: the console runs as the same uid as the agent and as the
environment's Odoo, so git sees nothing foreign about the copy. What defends it is that
it changes hands only while nothing else can write in it — the environment's own Odoo
mounts it read only, and deploys wait while a console holds it — and that it is taken
back, after the console's container is gone, by closing it to anyone but its owner,
rewriting every git config it holds from a list of keys git needs and nothing else,
and removing hooks and anything that points outside the copy.

A copy gitd made borrows its objects from gitd's pools. The copy's own link to its pool is
not kept but written again, from what the agent knows rather than from what the console
left: the repository the agent says it is, its pool, and that pool's `shallow`. A
submodule's link is kept only when it names a real pool, which the console could only
ever read.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
import re
import shutil
import stat

from dooservice_git.checkout import Layout
from dooservice_git.errors import TamperedWorkingCopyError
from dulwich.config import ConfigFile

from dooservice_models.constants import OPERATOR_GID, OPERATOR_UID

from .pool_link import PoolLink

log = logging.getLogger(__name__)

SAFE_URL = re.compile(r"^(git@[\w.-]+:|ssh://|https://)[^\s]+$")
SAFE_FETCH = re.compile(r"^\+?refs/heads/[^:\s]+:refs/remotes/origin/[^\s]+$")
KEPT_KEYS = re.compile(
    r"^(core\.(repositoryformatversion|filemode|logallrefupdates|ignorecase|precomposeunicode)"
    r"|branch\.[^\s]+\.(remote|merge)"
    r"|submodule\.[^\s]+\.(url|active)"
    r"|remote\.origin\.(url|fetch)"
    r"|gitd\.(url|pool|branch)"
    r"|user\.(name|email))$"
)
QUARANTINE = ".git-untrusted"
SHARED_BITS = stat.S_ISUID | stat.S_ISGID | stat.S_IWGRP | stat.S_IWOTH
DEFAULT_FETCH = "+refs/heads/*:refs/remotes/origin/*"
REDIRECTIONS = ("commondir", "config.worktree", "worktrees", "objects/info/http-alternates")
ALTERNATES = "objects/info/alternates"


class WorkingCopyGuard:
    def __init__(
        self,
        addons_dir: Path,
        console_owner: tuple[int, int] = (OPERATOR_UID, OPERATOR_GID),
        agent_owner: tuple[int, int] | None = None,
        pools_dir: Path | None = None,
    ) -> None:
        self.addons_dir = addons_dir
        self.git_dir = addons_dir / ".git"
        self.console_owner = console_owner
        self.agent_owner = agent_owner or (os.getuid(), os.getgid())
        self.layout = Layout.containing(addons_dir)
        self.pools_dir = (pools_dir or self.layout.pools_dir).resolve()

    def lend(self) -> None:
        """Hand the copy to the console's user. Nothing may be running in it yet."""
        self.change_owner(*self.console_owner)

    def reclaim(self, remote_url: str | None) -> None:
        """Make the copy safe for the agent's git again. The console's container must be gone.

        The copy is first closed — owner back to the agent, nothing writable by group or
        others, no setuid bits — and only then cleaned: once no directory can change
        under it, nothing can be swapped for a link between the check and the write.

        A copy that cannot be made safe stops being a repository: its `.git` is moved
        aside, git finds nothing to run, and the next deploy fails saying so. An
        environment that cannot deploy is a problem somebody sees; a hook that ran on
        the host is one nobody does.
        """
        try:
            self.restore_owner()
            if self.git_dir.is_symlink() or not self.git_dir.is_dir():
                raise TamperedWorkingCopyError(str(self.addons_dir), ".git is not a directory")
            self.drop_escaping_links()
            for git_dir in self.git_dirs():
                self.seal(git_dir, remote_url if git_dir == self.git_dir else None)
            self.check_gitfiles()
            PoolLink(self.layout).restore(self.git_dir, remote_url)
        except Exception:
            self.quarantine()
            raise

    def quarantine(self) -> None:
        if self.git_dir.is_symlink() or self.git_dir.is_file():
            self.git_dir.unlink()
        elif self.git_dir.is_dir():
            self.git_dir.rename(self.addons_dir / QUARANTINE)
        log.error("The working copy at %s is no longer a repository until it is cloned again", self.addons_dir)

    def change_owner(self, uid: int, gid: int) -> None:
        """Every entry, links included, without following one."""
        os.lchown(self.addons_dir, uid, gid)
        for root, directories, files in os.walk(self.addons_dir, followlinks=False):
            for name in (*directories, *files):
                os.lchown(os.path.join(root, name), uid, gid)

    def restore_owner(self) -> None:
        """Back to the agent, top down, closing each directory before looking inside it.

        Every directory is the agent's and writable by nobody else before its entries are
        listed, so what is listed is what is there when it is changed.
        """
        self.take(self.addons_dir)
        for root, directories, files in os.walk(self.addons_dir, followlinks=False):
            for name in (*directories, *files):
                self.take(Path(root) / name)

    def take(self, path: Path) -> None:
        status = os.lstat(path)
        os.lchown(path, *self.agent_owner)
        if not stat.S_ISLNK(status.st_mode):
            os.chmod(path, stat.S_IMODE(status.st_mode) & ~SHARED_BITS)

    def drop_escaping_links(self) -> None:
        """Symlinks inside `.git` git never makes; outside it, only ones that stay inside."""
        top = self.addons_dir.resolve()
        for root, directories, files in os.walk(self.addons_dir, followlinks=False):
            inside_git = Path(root).is_relative_to(self.git_dir)
            for name in (*directories, *files):
                path = Path(root) / name
                if not path.is_symlink():
                    continue
                if inside_git or not path.resolve().is_relative_to(top):
                    log.warning("Removing link %s left by a console", path)
                    path.unlink()

    def git_dirs(self) -> list[Path]:
        """The repository's own git directory and every one nested in it or in the tree."""
        found = [self.git_dir]
        for root, directories, _ in os.walk(self.addons_dir, followlinks=False):
            for name in directories:
                candidate = Path(root) / name
                if candidate == self.git_dir:
                    continue
                if (candidate / "HEAD").is_file() and (candidate / "objects").is_dir():
                    found.append(candidate)
        return found

    def seal(self, git_dir: Path, remote_url: str | None) -> None:
        hooks = git_dir / "hooks"
        if hooks.exists():
            shutil.rmtree(hooks)
        hooks.mkdir()
        for name in REDIRECTIONS:
            target = git_dir / name
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
        alternates = git_dir / ALTERNATES
        own = git_dir == self.git_dir
        if (alternates.exists() or alternates.is_symlink()) and (own or not self.borrows_from_pools(alternates)):
            if alternates.is_dir() and not alternates.is_symlink():
                shutil.rmtree(alternates)
            else:
                alternates.unlink()
        self.rewrite_config(git_dir / "config", remote_url)

    def borrows_from_pools(self, alternates: Path) -> bool:
        """An `alternates` file that names gitd's pools and nothing else."""
        if alternates.is_symlink() or not alternates.is_file():
            return False
        lines = [line.strip() for line in alternates.read_text(errors="replace").splitlines() if line.strip()]
        return bool(lines) and all(self.is_pool(Path(line), "objects") for line in lines)

    def is_pool(self, path: Path, inside: str = "") -> bool:
        """A pool's directory — or, with `inside`, that directory of a pool — that exists."""
        pool = path.parent if inside else path
        return (
            path.is_absolute()
            and (not inside or path.name == inside)
            and pool.suffix == ".git"
            and path.resolve() == path
            and path.resolve().is_relative_to(self.pools_dir)
            and path.is_dir()
        )

    def rewrite_config(self, path: Path, remote_url: str | None) -> None:
        """Only the keys git needs to fetch, check out and commit; the origin is ours.

        Read and written with dulwich, the one thing on this platform that reads git's
        configuration format. Re-rendering the file is the point here and not a loss:
        what is not on the list is exactly what must not survive a console session.
        """
        kept = [(name, value) for name, value in self.entries(path) if self.worth_keeping(name, value, remote_url)]
        if remote_url is not None:
            kept.append(("remote.origin.url", remote_url))
            if not any(name == "remote.origin.fetch" for name, _ in kept):
                kept.append(("remote.origin.fetch", DEFAULT_FETCH))

        config = ConfigFile()
        config.set(("core",), "repositoryformatversion", "0")
        config.set(("core",), "bare", "false")
        for name, value in kept:
            section, _, key = name.rpartition(".")
            if (section, key) != ("core", "repositoryformatversion"):
                config.set(tuple(section.split(".", maxsplit=1)), key, value)
        path.unlink(missing_ok=True)
        config.write_to_path(str(path))

    @staticmethod
    def entries(path: Path) -> list[tuple[str, str]]:
        """Every `section.key = value` in the file, or none when it cannot be read."""
        try:
            config = ConfigFile.from_path(str(path))
        except (ValueError, OSError):
            return []
        return [
            (".".join([*(part.decode() for part in section), key.decode()]), value.decode())
            for section in config.sections()
            for key, value in config.items(section)
        ]

    def worth_keeping(self, name: str, value: str, remote_url: str | None) -> bool:
        if not KEPT_KEYS.match(name) or "\n" in value:
            return False
        if name in ("gitd.url", "gitd.pool"):
            return False
        if name == "gitd.history":
            return value in ("full", "tips")
        pool_url = value.startswith("file://") and self.is_pool(Path(value.removeprefix("file://")))
        if name.endswith(".url") and not SAFE_URL.match(value) and not pool_url:
            return False
        if name == "remote.origin.fetch" and not SAFE_FETCH.match(value):
            return False
        return not (name == "remote.origin.url" and remote_url is not None)

    def check_gitfiles(self) -> None:
        """A `.git` file must lead into this repository's own modules, nowhere else."""
        modules = (self.git_dir / "modules").resolve()
        for root, directories, files in os.walk(self.addons_dir, followlinks=False):
            if ".git" in directories:
                directories.remove(".git")
            if ".git" not in files:
                continue
            gitfile = Path(root) / ".git"
            content = gitfile.read_text(errors="replace").strip()
            target = (Path(root) / content.removeprefix("gitdir:").strip()).resolve()
            if not content.startswith("gitdir:") or not target.is_relative_to(modules):
                log.warning("Removing gitfile %s left by a console", gitfile)
                gitfile.unlink()
