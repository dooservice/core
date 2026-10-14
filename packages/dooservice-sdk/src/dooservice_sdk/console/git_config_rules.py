"""Which lines of a working copy's git config the agent keeps after a console used it.

Only plain settings survive, by name, and an address or a refspec only when it is one of
the shapes git uses to fetch: anything else could make the agent's own git run a command.
String methods, no patterns, so the rule reads the way it is meant.
"""

from __future__ import annotations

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


class GitConfigRules:
    @staticmethod
    def kept(name: str) -> bool:
        """A setting on the list, or a branch's or submodule's own, whatever it is called."""
        if name in KEPT_NAMES:
            return True
        section, _, rest = name.partition(".")
        subsection, _, key = rest.rpartition(".")
        return key in KEPT_PER_NAME.get(section, ()) and bool(subsection) and not GitConfigRules.spaced(subsection)

    @staticmethod
    def safe_url(value: str) -> bool:
        """`git@host:path`, `ssh://…` or `https://…`, with no space anywhere."""
        if not value or GitConfigRules.spaced(value):
            return False
        for scheme in URL_SCHEMES:
            if value.startswith(scheme):
                return len(value) > len(scheme)
        if not value.startswith(SSH_USER):
            return False
        host, colon, path = value.removeprefix(SSH_USER).partition(":")
        return bool(colon and host and path) and all(c.isalnum() or c in "_.-" for c in host)

    @staticmethod
    def safe_fetch(value: str) -> bool:
        """`[+]refs/heads/<branch>:refs/remotes/origin/<branch>` and nothing more."""
        if GitConfigRules.spaced(value):
            return False
        source, colon, target = value.removeprefix("+").partition(":")
        return (
            bool(colon)
            and source.startswith(FETCH_SOURCE)
            and len(source) > len(FETCH_SOURCE)
            and target.startswith(FETCH_TARGET)
            and len(target) > len(FETCH_TARGET)
        )

    @staticmethod
    def spaced(text: str) -> bool:
        return any(c.isspace() for c in text)
