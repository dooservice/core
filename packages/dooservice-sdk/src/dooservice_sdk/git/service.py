from __future__ import annotations

import asyncio
import hashlib
import logging
from pathlib import Path
import shutil
import subprocess

import pygit2

from ..errors import CommitNotFoundError, ProjectKeyMissingError, RepositoryNotReadError
from . import repos
from .extra import ExtraAddons
from .submodules import Submodules

log = logging.getLogger(__name__)


class GitSyncResult:
    def __init__(self, commit: str, pending_submodules: list[str]) -> None:
        self.commit = commit
        self.pending_submodules = pending_submodules


class GitService:
    @staticmethod
    def key_name(project_name: str) -> str:
        """El comentario que lleva una clave: `dooservice-<proyecto>-deploy`.

        Es lo que se lee en la lista de claves de despliegue de GitHub, y el patrón con el
        que están puestas las que ya hay instaladas.
        """
        return f"dooservice-{project_name}-deploy"

    def __init__(self, projects_dir: Path, accept_local: bool = False) -> None:
        self.projects_dir = projects_dir
        #: What the customer's repository declares, and what the platform adds beside it.
        #: Two different things with two different owners, so two different objects.
        self.submodules = Submodules(self)
        self.extra = ExtraAddons(self)
        #: Whether an address on this disk may be checked out. False everywhere but in the
        #: tests: a `.gitmodules` pointing at a local path would check another project's
        #: code out into this one.
        self.accept_local = accept_local
        #: One commit is all an environment needs. A repository served from this disk
        #: refuses a shallow fetch, and that only ever happens in the tests.
        self.depth = 0 if accept_local else 1

    def may_fetch(self, url: str) -> bool:
        """Whether this address is one the platform will fetch.

        `understood` answers with a bool, so comparing it against None accepted every
        address ever written, which is the whole guard gone: `ext::sh -c …` reaches a
        shell and `file://` reaches another project's code on the same disk.
        """
        return repos.Address.understood(url) or (self.accept_local and url.startswith("file://"))

    def env_dir(self, project_name: str, env_name: str) -> Path:
        return self.projects_dir / project_name / env_name

    def addons_dir(self, project_name: str, env_name: str) -> Path:
        """The customer's own repository, where it has always been.

        It is mounted on its own, so their working copy is the whole of what the platform
        shows as theirs, and nothing of ours is ever written inside it.
        """
        return self.env_dir(project_name, env_name) / "addons"

    def extra_dir(self, project_name: str, env_name: str) -> Path:
        """Where the repositories the platform adds are checked out: beside theirs.

        A sibling directory rather than a folder inside their repository, so adding an
        addon never shows up as a change of theirs and nothing has to be hidden from
        their `git status`.
        """
        return self.env_dir(project_name, env_name) / "extra-addons"

    def project_key_path(self, project_name: str) -> Path:
        return self.projects_dir / project_name / "deploy_key" / "id_ed25519"

    def submodule_key_dir(self, project_name: str, repo_url: str) -> Path:
        url_hash = hashlib.sha256(repo_url.encode()).hexdigest()[:16]
        return self.projects_dir / project_name / "submodule_keys" / url_hash

    def generate_key(self, key_dir: Path, comment: str) -> dict[str, str]:
        private_key = key_dir / "id_ed25519"
        public_key  = key_dir / "id_ed25519.pub"
        key_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
        if not private_key.exists():
            subprocess.run(
                ["ssh-keygen", "-t", "ed25519", "-C", comment, "-f", str(private_key), "-N", ""],
                check=True, capture_output=True, text=True,
            )
            private_key.chmod(0o600)
            public_key.chmod(0o644)
        return {"public_key": public_key.read_text().strip(), "key_path": str(private_key)}

    def setup_project_key(self, project_name: str) -> dict[str, str]:
        return self.generate_key(
            self.projects_dir / project_name / "deploy_key",
            self.key_name(project_name),
        )

    def setup_submodule_key(self, project_name: str, repo_url: str) -> dict[str, str]:
        """La clave con la que este proyecto lee un repositorio suyo.

        Lleva el nombre del proyecto, como la del repositorio principal: es lo que se ve
        en la lista de claves de despliegue de GitHub, y "dooservice-submodule" no decía
        de quién era ni servía para reconocerla entre varias.
        """
        key_dir = self.submodule_key_dir(project_name, repo_url)
        result  = self.generate_key(key_dir, self.key_name(project_name))
        (key_dir / "url.txt").write_text(repo_url)
        return result

    def delete_submodule_key(self, project_name: str, repo_url: str) -> None:
        key_dir = self.submodule_key_dir(project_name, repo_url)
        if key_dir.exists():
            shutil.rmtree(key_dir)

    def load_submodule_keys(self, project_name: str) -> dict[str, Path]:
        keys_dir = self.projects_dir / project_name / "submodule_keys"
        if not keys_dir.exists():
            return {}
        return {
            (entry / "url.txt").read_text().strip(): entry / "id_ed25519"
            for entry in keys_dir.iterdir()
            if (entry / "url.txt").exists() and (entry / "id_ed25519").exists()
        }

    def callbacks(self, project_name: str) -> pygit2.RemoteCallbacks:
        """Credentials for the project's own repository. Submodules are git's business.

        The key has to be there, and both halves of it: libgit2 needs the public one
        beside the private one, and offering a key that is not on disk gets answered with
        `remote rejected authentication: Failed getting response` — a message about SSH
        that says nothing about what is actually missing. So it is checked here, where
        the answer is known.
        """
        key = self.project_key_path(project_name)
        if not key.exists() or not key.with_suffix(key.suffix + ".pub").exists():
            raise ProjectKeyMissingError(project_name, str(key))
        return pygit2.RemoteCallbacks(
            credentials=pygit2.Keypair("git", f"{key}.pub", str(key), ""),
            certificate_check=lambda *ignored: True,
        )

    async def clone(self, project_name: str, env_name: str, repo_url: str, branch: str) -> GitSyncResult:
        try:
            repo = await asyncio.to_thread(
                pygit2.clone_repository,
                repo_url,
                str(self.addons_dir(project_name, env_name)),
                checkout_branch=branch or None,
                callbacks=self.callbacks(project_name),
            )
        except pygit2.GitError as error:
            raise RepositoryNotReadError(
                repo_url, str(self.project_key_path(project_name)), str(error)
            ) from error
        pending = await self.submodules.update(repo, project_name)
        return GitSyncResult(str(repo.head.target), pending)

    async def pull(self, project_name: str, env_name: str, branch: str = "") -> GitSyncResult:
        commit = await self.fetch_only(project_name, env_name, branch)
        repo   = pygit2.Repository(str(self.addons_dir(project_name, env_name)))
        pending = await self.submodules.update(repo, project_name)
        return GitSyncResult(commit, pending)

    async def fetch_only(self, project_name: str, env_name: str, branch: str = "") -> str:
        """Poner la copia del proyecto en la punta de su rama, sin tocar los submódulos.

        Lo que hace falta cuando se acaba de declarar uno: el commit que lo declara tiene
        que estar aquí para que el `.gitmodules` lo mencione. Traer los submódulos es el
        paso siguiente, y ahí se decide si son todos o uno.
        """
        repo   = pygit2.Repository(str(self.addons_dir(project_name, env_name)))
        branch = branch or repo.head.shorthand
        try:
            await asyncio.to_thread(
                repo.remotes["origin"].fetch, [branch], callbacks=self.callbacks(project_name)
            )
        except pygit2.GitError as error:
            raise RepositoryNotReadError(
                repo.remotes["origin"].url or "", str(self.project_key_path(project_name)), str(error)
            ) from error
        remote_commit = repo.references[f"refs/remotes/origin/{branch}"].peel(pygit2.Commit)
        repo.reset(remote_commit.id, pygit2.enums.ResetMode.HARD)
        return str(remote_commit.id)

    async def checkout(self, project_name: str, env_name: str, commit_sha: str) -> None:
        repo   = pygit2.Repository(str(self.addons_dir(project_name, env_name)))
        target = repo.get(commit_sha)
        if target is None:
            raise CommitNotFoundError(commit_sha)
        repo.reset(target.id, pygit2.enums.ResetMode.HARD)
        await self.submodules.update(repo, project_name)
