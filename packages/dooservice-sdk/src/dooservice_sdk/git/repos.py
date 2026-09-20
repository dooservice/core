"""Whether a repository can be read from this server, and with what.

Every submodule used to be treated the same: generate a key, try to install it, leave it
"pending" when that failed — which is what a public repository and an unreachable one look
like from outside. So somebody was asked to authorize a key for `OCA/web`, which needs
none, and offered the same key for `odoo/enterprise`, where only Odoo can install one.

The repository is asked through libgit2: a key is an object, a token is an object, and
neither is ever a string on a command line. The address is used exactly as it was written
— an `https://` one is asked over HTTPS, a `git@` one over SSH — and anything else is
refused. Nothing is rewritten: an address nobody typed is an address nobody meant.
"""

from __future__ import annotations

import asyncio
from enum import StrEnum
from pathlib import Path
import tempfile

import msgspec
import pygit2

TOKEN_USER = "x-access-token"  # noqa: S105

SSH_PREFIX = "git@"
HTTPS_PREFIX = "https://"


class RepoAccess(StrEnum):
    PUBLIC = "public"
    REACHABLE = "reachable"
    DENIED = "denied"
    UNKNOWN = "unknown"


class RepoProbe(msgspec.Struct):
    url: str
    access: RepoAccess
    detail: str = ""

    @property
    def readable(self) -> bool:
        return self.access in (RepoAccess.PUBLIC, RepoAccess.REACHABLE)


def repo_folder(url: str) -> str:
    """The folder a repository gets: its own name, as written in the address.

    `git@github.com:OCA/web.git` and `https://github.com/OCA/web` both become `web`, so an
    environment's addons directory reads like the list of what it loads.
    """
    name = url.strip().removesuffix("/").removesuffix(".git").replace(":", "/").rstrip("/")
    return name.rsplit("/", maxsplit=1)[-1] or "repo"


def understood(url: str) -> bool:
    """Whether this is an address the platform will fetch, as written."""
    text = url.strip()
    return text.startswith((SSH_PREFIX, HTTPS_PREFIX)) and " " not in text


def credentials(key: Path | None = None, token: str = "") -> pygit2.RemoteCallbacks | None:
    """What libgit2 authenticates with: an SSH key, an account token, or nothing.

    The token only ever reaches this function in memory: it was sealed for this agent and
    opened when the job arrived, and it is gone when the job ends.
    """
    if key and key.exists():
        return pygit2.RemoteCallbacks(credentials=pygit2.Keypair("git", f"{key}.pub", str(key), ""))
    if token:
        return pygit2.RemoteCallbacks(credentials=pygit2.UserPass(TOKEN_USER, token))
    return None


async def probe(url: str, key: Path | None = None, token: str = "") -> RepoProbe:
    """Ask the repository, from the cheapest answer to the most privileged.

    An HTTPS address is asked with nothing first, because a public repository should never
    cost anybody a key. An SSH one cannot be asked that way — GitHub refuses a connection
    carrying no key whatever the repository's visibility — so it goes straight to the key.
    The account token is last: it opens everything that account sees.
    """
    if not understood(url):
        return RepoProbe(url, RepoAccess.DENIED, UNREADABLE_ADDRESS)
    if url.startswith(HTTPS_PREFIX) and (await ask(url)).readable:
        return RepoProbe(url, RepoAccess.PUBLIC)
    if key and key.exists() and (with_key := await ask(url, key=key)).readable:
        return with_key
    if token and url.startswith(HTTPS_PREFIX):
        return await ask(url, token=token)
    return RepoProbe(url, RepoAccess.DENIED, NOT_PUBLIC)


async def ask(url: str, key: Path | None = None, token: str = "") -> RepoProbe:
    """One `ls-remote`, through libgit2 rather than through a shell."""
    return await asyncio.to_thread(listed, url, key, token)


def listed(url: str, key: Path | None, token: str = "") -> RepoProbe:
    """Ask the remote for its refs. Nothing is cloned and nothing is kept.

    libgit2 wants a repository to hang the remote off, so it gets an empty one that is
    thrown away with the answer.
    """
    with tempfile.TemporaryDirectory(prefix="dooservice-probe-") as scratch:
        remote = pygit2.init_repository(scratch, bare=True).remotes.create_anonymous(url)
        try:
            remote.ls_remotes(callbacks=credentials(key, token))
        except pygit2.GitError as error:
            return RepoProbe(url, RepoAccess.DENIED, reason(error))
    return RepoProbe(url, RepoAccess.REACHABLE)


UNREADABLE_ADDRESS = "the address is neither git@host:owner/repo nor https://host/owner/repo"
NOT_PUBLIC = "not public: it needs a credential, or it does not exist"


def reason(error: Exception) -> str:
    """libgit2's complaint, in words somebody can act on.

    Asked anonymously, a host answers a private repository and one that does not exist the
    same way: it wants a credential. Telling them apart from outside is impossible, and
    pretending otherwise sends people hunting for a typo that is not there.
    """
    said = str(error).strip()
    lowered = said.lower()
    if "authentication required" in lowered:
        return NOT_PUBLIC
    if "authentication replays" in lowered or "authentication failed" in lowered:
        return "the credential offered was refused"
    if "not found" in lowered or "404" in lowered:
        return "not found with the credential offered"
    return said or "the repository refused the connection"
