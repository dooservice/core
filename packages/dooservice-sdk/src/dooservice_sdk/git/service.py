from __future__ import annotations

import asyncio
import hashlib
import logging
from pathlib import Path
import shutil
import subprocess

import pygit2

from ..errors import CommitNotFoundError

log = logging.getLogger(__name__)


class GitSyncResult:
    def __init__(self, commit: str, pending_submodules: list[str]) -> None:
        self.commit = commit
        self.pending_submodules = pending_submodules


class GitService:
    def __init__(self, projects_dir: Path) -> None:
        self.projects_dir = projects_dir

    def env_dir(self, project_name: str, env_name: str) -> Path:
        return self.projects_dir / project_name / env_name

    def addons_dir(self, project_name: str, env_name: str) -> Path:
        return self.env_dir(project_name, env_name) / "addons"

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
            f"dooservice-{project_name}",
        )

    def setup_submodule_key(self, project_name: str, repo_url: str) -> dict[str, str]:
        key_dir = self.submodule_key_dir(project_name, repo_url)
        result  = self.generate_key(key_dir, "dooservice-submodule")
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
        """Credentials for the project's own repository. Submodules are git's business."""
        key = self.project_key_path(project_name)
        return pygit2.RemoteCallbacks(
            credentials=lambda *ignored: pygit2.Keypair("git", f"{key}.pub", str(key), ""),
            certificate_check=lambda *ignored: True,
        )

    async def clone(self, project_name: str, env_name: str, repo_url: str, branch: str) -> GitSyncResult:
        repo = await asyncio.to_thread(
            pygit2.clone_repository,
            repo_url,
            str(self.addons_dir(project_name, env_name)),
            checkout_branch=branch or None,
            callbacks=self.callbacks(project_name),
        )
        pending = await self.update_submodules(repo, project_name)
        return GitSyncResult(str(repo.head.target), pending)

    async def pull(self, project_name: str, env_name: str, branch: str = "") -> GitSyncResult:
        repo   = pygit2.Repository(str(self.addons_dir(project_name, env_name)))
        branch = branch or repo.head.shorthand

        await asyncio.to_thread(
            repo.remotes["origin"].fetch, [branch],
            callbacks=self.callbacks(project_name),
        )

        remote_commit = repo.references[f"refs/remotes/origin/{branch}"].peel(pygit2.Commit)
        repo.reset(remote_commit.id, pygit2.GIT_RESET_HARD)
        pending = await self.update_submodules(repo, project_name)
        return GitSyncResult(str(remote_commit.id), pending)

    async def checkout(self, project_name: str, env_name: str, commit_sha: str) -> None:
        repo   = pygit2.Repository(str(self.addons_dir(project_name, env_name)))
        target = repo.get(commit_sha)
        if target is None:
            raise CommitNotFoundError(commit_sha)
        repo.reset(target.id, pygit2.GIT_RESET_HARD)
        await self.update_submodules(repo, project_name)

    async def sync_submodules(self, project_name: str, env_name: str) -> list[str]:
        repo = pygit2.Repository(str(self.addons_dir(project_name, env_name)))
        return await self.update_submodules(repo, project_name)

    async def update_submodules(self, repo: pygit2.Repository, project_name: str) -> list[str]:
        submodule_keys = self.load_submodule_keys(project_name)
        project_key    = self.project_key_path(project_name)
        pending: list[str] = []

        for submodule in repo.submodules:
            if not submodule.url:
                continue
            key_path = submodule_keys.get(submodule.url, project_key)
            try:
                await asyncio.to_thread(self.fetch_submodule, repo.workdir, submodule.path, key_path)
            except subprocess.CalledProcessError as error:
                log.warning("submodule %s not fetched for %s: %s", submodule.url, project_name, error.stderr.strip())
                pending.append(submodule.url)
        return pending

    def fetch_submodule(self, workdir: str, path: str, key_path: Path) -> None:
        """Check out one submodule at the commit the superproject pinned.

        Left to git, which knows that `--depth 1` means the pinned commit and not the
        tip of some branch — a distinction libgit2 does not make, and the reason this
        used to fail with `object not found`.

        Git runs here as root, on a tree a console may have written, so it runs with
        hooks, fsmonitor and every transport but the network ones switched off from the
        command line, where the repository's own config cannot override them. A
        `.gitmodules` pointing at a path on this disk would otherwise check another
        project's code out into this one.
        """
        subprocess.run(
            [
                "git", "-C", workdir,
                "-c", f"core.sshCommand=ssh -i {key_path} -o IdentitiesOnly=yes -o StrictHostKeyChecking=no",
                *HARDENED_GIT,
                "submodule", "update", "--init", "--depth", "1", "--", path,
            ],
            check=True, capture_output=True, text=True,
        )


HARDENED_GIT = (
    "-c", "core.hooksPath=/dev/null",
    "-c", "core.fsmonitor=false",
    "-c", "protocol.allow=never",
    "-c", "protocol.file.allow=never",
    "-c", "protocol.ext.allow=never",
    "-c", "protocol.ssh.allow=always",
    "-c", "protocol.https.allow=always",
)
