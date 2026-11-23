"""A console's limits, the labels on its containers, and the git rules of its working copy."""

from __future__ import annotations

import stat

REQUEST_LIMIT_BYTES = 64 * 1024
MAX_LOG_LINES = 5000
RECORDED_CHARACTERS = 2000

KEPT_NAMES = frozenset(
    {
        "core.repositoryformatversion",
        "core.filemode",
        "core.logallrefupdates",
        "core.ignorecase",
        "core.precomposeunicode",
        "remote.origin.url",
        "remote.origin.fetch",
        "gitd.url",
        "gitd.pool",
        "gitd.branch",
        "gitd.history",
        "user.name",
        "user.email",
    }
)
KEPT_PER_NAME = {"branch": frozenset({"remote", "merge"}), "submodule": frozenset({"url", "active"})}
URL_SCHEMES = ("ssh://", "https://")
SSH_USER = "git@"
FETCH_SOURCE = "refs/heads/"
FETCH_TARGET = "refs/remotes/origin/"


CHANGES_UNTIL_FILE = "changes-until"
WRITE_CREDENTIALS_FILE = "write-credentials"

READ_ROLE_PREFIX = "console_ro_"
READ_ROLE_POOL = 3
STARTUP_MARKER = "base.partially_updated_database"

LABEL_CONSOLE_SESSION = "dooservice.console_session"
LABEL_CONSOLE_ENVIRONMENT = "dooservice.console_environment"
LABEL_CONSOLE_ADDONS = "dooservice.console_addons"
LABEL_CONSOLE_REMOTE = "dooservice.console_remote"

QUARANTINE = ".git-untrusted"
SHARED_BITS = stat.S_ISUID | stat.S_ISGID | stat.S_IWGRP | stat.S_IWOTH
DEFAULT_FETCH = "+refs/heads/*:refs/remotes/origin/*"
REDIRECTIONS = ("commondir", "config.worktree", "worktrees", "objects/info/http-alternates")
ALTERNATES = "objects/info/alternates"

#: The file that declares a repository's submodules, and how deep in a tree it is looked for.
GITMODULES_FILE = ".gitmodules"
GITMODULES_DEPTH = 4
#: Repositories a console's `.gitmodules` may ask to see; more are ignored.
POOLS_MOST_DECLARED = 64
#: The one host asked whether a repository is public, and how long it is given to answer.
PUBLIC_REPO_HOST = "github.com"
PUBLIC_REPO_TIMEOUT_SECONDS = 5
