"""Doing git on this disk: bringing a customer's code onto it and keeping it current.

Needs libgit2, which travels inside pygit2 and therefore inside the agent's binary, so
the platform asks nothing of the server it runs on. Installed with
`dooservice-git[checkout]`; importing this from anywhere without it fails at once, which
is the point — the orchestrator understands git and never does any.

`Git` is the whole of it in one object, because everything here shares one answer to
where things live on disk. Each part is still its own subject and its own file: what a
path is, what a key is, what fetching is.
"""

from __future__ import annotations

from pathlib import Path

from .extra import ExtraAddon, ExtraAddonResult, ExtraAddons
from .fetch import Fetch, Fetched
from .keys import Keys
from .layout import Layout
from .probe import RepoAccess, RepoProbe, probe
from .submodules import Submodules

__all__ = [
    "ExtraAddon",
    "ExtraAddonResult",
    "ExtraAddons",
    "Fetch",
    "Fetched",
    "Git",
    "Keys",
    "Layout",
    "RepoAccess",
    "RepoProbe",
    "Submodules",
    "probe",
]


class Git:
    """Everything this server does with git, for one directory of projects."""

    def __init__(self, projects_dir: Path, accept_local: bool = False) -> None:
        self.where = Layout(projects_dir)
        self.keys = Keys(self.where)
        #: What the customer's repository declares, and what the platform adds beside it.
        #: Two different things with two different owners, so two different objects.
        self.submodules = Submodules(self.where, self.keys, accept_local)
        self.extra = ExtraAddons(self.where, accept_local)
        self.fetch = Fetch(self.where, self.keys, self.submodules, accept_local)
