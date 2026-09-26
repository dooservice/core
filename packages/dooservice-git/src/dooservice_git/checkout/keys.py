"""The deploy keys this server reads repositories with.

Two kinds, and the difference is who they open. The project's own key opens the
customer's repository; a repository key opens one of the repositories that repository
declares. Both are generated here and the private half never leaves this disk — what
travels is the public half, which is what somebody pastes into a repository's settings.

A key is found by which repository it belongs to and not by the address it was made for.
Naming it after the address meant a key made from one shape of it was invisible to a
checkout reading the other, and the submodule reported itself as waiting for a key that
was already in place.
"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import pygit2

from ..errors import ProjectKeyMissingError
from ..repo import Repo
from .layout import Layout


class Keys:
    def __init__(self, layout: Layout) -> None:
        self.layout = layout

    @staticmethod
    def named_for(project_name: str) -> str:
        """The comment a key carries: `dooservice-<project>-deploy`.

        It is what shows in GitHub's list of deploy keys, and the pattern the ones
        already installed were added with.
        """
        return f"dooservice-{project_name}-deploy"

    def for_project(self, project_name: str) -> dict[str, str]:
        return self.generate(
            self.layout.project_key_path(project_name).parent, self.named_for(project_name)
        )

    def for_repo(self, project_name: str, repo: Repo) -> dict[str, str]:
        """The key this project reads one of its repositories with.

        It carries the project's name, like the main repository's: that is what shows in
        GitHub's list of deploy keys, and "dooservice-submodule" said whose it was not,
        nor helped tell one from another.
        """
        key_dir = self.layout.key_dir(project_name, repo)
        result = self.generate(key_dir, self.named_for(project_name))
        (key_dir / "repo.txt").write_text(repo.https)
        return result

    def forget(self, project_name: str, repo: Repo) -> None:
        for key_dir in self.directories_of(project_name, repo):
            shutil.rmtree(key_dir)

    def of_project(self, project_name: str) -> dict[Repo, Path]:
        """Every repository key on this disk, by the repository it opens.

        Directories written before keys were named by repository carry the address they
        were made for in `url.txt`; the ones written since carry the repository in
        `repo.txt`. Both are read, so an upgrade needs nothing done to a server.
        """
        keys_dir = self.layout.keys_dir(project_name)
        if not keys_dir.exists():
            return {}
        found: dict[Repo, Path] = {}
        for entry in sorted(keys_dir.iterdir()):
            private = entry / "id_ed25519"
            repo = self.repo_of(entry)
            if repo is not None and private.exists():
                found.setdefault(repo, private)
        return found

    @staticmethod
    def repo_of(key_dir: Path) -> Repo | None:
        for name in ("repo.txt", "url.txt"):
            written = key_dir / name
            if written.exists():
                return Repo.of(written.read_text().strip())
        return None

    def directories_of(self, project_name: str, repo: Repo) -> list[Path]:
        """Every directory holding a key for this repository, old naming included."""
        keys_dir = self.layout.keys_dir(project_name)
        if not keys_dir.exists():
            return []
        return [entry for entry in keys_dir.iterdir() if entry.is_dir() and self.repo_of(entry) == repo]

    @staticmethod
    def generate(key_dir: Path, comment: str) -> dict[str, str]:
        private_key = key_dir / "id_ed25519"
        public_key = key_dir / "id_ed25519.pub"
        key_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
        if not private_key.exists():
            subprocess.run(
                ["ssh-keygen", "-t", "ed25519", "-C", comment, "-f", str(private_key), "-N", ""],
                check=True, capture_output=True, text=True,
            )
            private_key.chmod(0o600)
            public_key.chmod(0o644)
        return {"public_key": public_key.read_text().strip(), "key_path": str(private_key)}

    def callbacks(self, project_name: str) -> pygit2.RemoteCallbacks:
        """Credentials for the project's own repository. Submodules are git's business.

        The key has to be there, and both halves of it: libgit2 needs the public one
        beside the private one, and offering a key that is not on disk gets answered with
        `remote rejected authentication: Failed getting response` — a message about SSH
        that says nothing about what is actually missing. So it is checked here, where
        the answer is known.
        """
        key = self.layout.project_key_path(project_name)
        if not key.exists() or not key.with_suffix(key.suffix + ".pub").exists():
            raise ProjectKeyMissingError(project_name, str(key))
        return pygit2.RemoteCallbacks(
            credentials=pygit2.Keypair("git", f"{key}.pub", str(key), ""),
            certificate_check=lambda *ignored: True,
        )
