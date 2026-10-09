"""What this server can read a project's repositories with, as gitd takes it.

Every key and the account token, each bound to the repositories it opens: a repository's
own key to that repository, the account token to GitHub, and the project's key to
anything — it is the one pasted into GitHub most of the time, submodules included. gitd
tries the most specific first and nothing at all last, so it is the same order a checkout
here always tried them in, and a fork that takes no key is read with the token.
"""

from __future__ import annotations

from pathlib import Path

from ...gitd.requests import Credential
from ...repo import Repo
from ..keys import Keys
from ..layout import Layout


class GitdCredentials:
    github = "https://github.com"

    def __init__(self, layout: Layout, keys: Keys) -> None:
        self.layout = layout
        self.keys = keys

    def of_project(self, project_name: str, token: str = "") -> list[Credential]:
        given = [
            Credential(url_prefix=repo.https, ssh_key_path=str(key))
            for repo, key in self.keys.of_project(project_name).items()
        ]
        if token:
            given.append(Credential(url_prefix=GitdCredentials.github, https_token=token))
        project_key = self.layout.project_key_path(project_name)
        if project_key.exists():
            given.append(Credential(ssh_key_path=str(project_key)))
        return given

    @staticmethod
    def of_one(url: str, keys: list[Path], token: str = "") -> list[Credential]:
        """For one question about one repository: the keys asked with, then the token."""
        named = Repo.of(url)
        prefix = named.https if named else ""
        given = [Credential(url_prefix=prefix, ssh_key_path=str(key)) for key in keys if key.exists()]
        if token:
            given.append(Credential(url_prefix=GitdCredentials.github, https_token=token))
        return given

    @staticmethod
    def token_only(token: str) -> list[Credential]:
        return [Credential(url_prefix=GitdCredentials.github, https_token=token)] if token else []
