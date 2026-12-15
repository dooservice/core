"""Where everything an environment checks out lives on this disk.

One place answers it, because three parts of the platform have to agree: what the agent
writes, what Odoo is told to load, and what a console is lent. A path worked out twice is
two paths the day one of them changes.
"""

from __future__ import annotations

from pathlib import Path

from ..repo import Repo


class Layout:
    def __init__(self, projects_dir: Path) -> None:
        self.projects_dir = projects_dir

    @staticmethod
    def containing(addons_dir: Path) -> Layout:
        """The layout an environment's `addons` directory belongs to: three levels up."""
        return Layout(addons_dir.parents[2])

    def env_dir(self, project_name: str, env_name: str) -> Path:
        return self.projects_dir / project_name / env_name

    def config_dir(self, project_name: str, env_name: str) -> Path:
        return self.env_dir(project_name, env_name) / "config"

    def conf_path(self, project_name: str, env_name: str) -> Path:
        return self.config_dir(project_name, env_name) / "odoo.conf"

    def backups_dir(self, project_name: str, env_name: str) -> Path:
        return self.env_dir(project_name, env_name) / "backups"

    def addons_dir(self, project_name: str, env_name: str) -> Path:
        """The customer's own repository, where it has always been.

        It is mounted on its own, so their working copy is the whole of what the platform
        shows as theirs, and nothing of ours is ever written inside it.
        """
        return self.env_dir(project_name, env_name) / "addons"

    def workspace_dir(self, project_name: str, workspace_id: str) -> Path:
        """Where an AI agent works on a project's code, apart from every environment: gitd
        makes it, and only the agent writes in it."""
        return self.projects_dir / project_name / "workspaces" / workspace_id

    @property
    def pools_dir(self) -> Path:
        """Where gitd keeps one copy of each repository, beside the projects directory.

        Every workspace borrows its objects from there, so whatever runs git in one — a
        console — has to see this directory at the same path.
        """
        return self.projects_dir.parent / "gitd" / "pools"

    def pool_of(self, repo: Repo) -> Path:
        """Where gitd keeps the one copy of a repository: `<host>/<owner>/<name>.git`."""
        return self.pools_dir / repo.host / repo.owner / f"{repo.name}.git"

    def project_key_path(self, project_name: str) -> Path:
        return self.projects_dir / project_name / "deploy_key" / "id_ed25519"

    def keys_dir(self, project_name: str) -> Path:
        return self.projects_dir / project_name / "submodule_keys"

    def key_dir(self, project_name: str, repo: Repo) -> Path:
        """The key of one repository, in a directory named after which repository it is.

        It used to be named after the address as somebody wrote it, hashed. So a key
        generated for `git@github.com:OCA/web.git` was invisible to a checkout reading
        `https://github.com/OCA/web` out of the customer's `.gitmodules`: the submodule
        came back as waiting for a key that was already installed in GitHub.
        """
        return self.keys_dir(project_name) / repo.slug
