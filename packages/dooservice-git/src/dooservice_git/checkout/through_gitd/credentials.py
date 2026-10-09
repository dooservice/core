"""What this server reads a project's repositories with, as gitd takes it.

One credential per repository, decided by the orchestrator from what GitHub says about it
and sent with each job, so gitd never tries one after another:

* a private repository the connected account only collaborates on is read with the
  account's token, because no key of ours can be installed there;
* one with a key of its own (private, and administered by that account) with its key;
* anything else, the project's own repository and every public one, with the project's key.
"""

from __future__ import annotations

import msgspec

from ...gitd.requests import Credential
from ...repo import Repo
from ..keys import Keys
from ..layout import Layout


class Reading(msgspec.Struct, frozen=True):
    """What a job brings to read with: the account's token, opened in memory, and the
    repositories it is for. Every other repository is read with a key."""

    token:       str = ""
    token_repos: list[str] = msgspec.field(default_factory=list)


#: A job that brings no token: every repository is read with a key.
KEYS_ONLY = Reading()


class GitdCredentials:
    github = "https://github.com"

    def __init__(self, layout: Layout, keys: Keys) -> None:
        self.layout = layout
        self.keys = keys

    def of_project(self, project_name: str, reading: Reading = KEYS_ONLY) -> list[Credential]:
        through_token = {named.https for url in reading.token_repos if (named := Repo.of(url))}
        given = [
            Credential(url_prefix=repo.https, ssh_key_path=str(key))
            for repo, key in self.keys.of_project(project_name).items()
            if repo.https not in through_token
        ]
        if reading.token:
            given += [Credential(url_prefix=url, https_token=reading.token) for url in sorted(through_token)]
        project_key = self.layout.project_key_path(project_name)
        if project_key.exists():
            given.append(Credential(ssh_key_path=str(project_key)))
        return given

    @staticmethod
    def token_only(token: str) -> list[Credential]:
        return [Credential(url_prefix=GitdCredentials.github, https_token=token)] if token else []
