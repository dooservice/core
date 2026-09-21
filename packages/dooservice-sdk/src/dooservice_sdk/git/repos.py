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
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
import tempfile

import msgspec
import pygit2

TOKEN_USER = "x-access-token"  # noqa: S105

SSH_PREFIX = "git@"
HTTPS_PREFIX = "https://"
BRANCH_REF = "refs/heads/"


class RepoAccess(StrEnum):
    PUBLIC = "public"
    REACHABLE = "reachable"
    DENIED = "denied"
    UNKNOWN = "unknown"


class RepoProbe(msgspec.Struct):
    url: str
    access: RepoAccess
    detail: str = ""
    branches: list[str] = msgspec.field(default_factory=list)
    head: str = ""

    @property
    def readable(self) -> bool:
        return self.access in (RepoAccess.PUBLIC, RepoAccess.REACHABLE)


class Address:
    """What can be read off an address without asking anybody.

    An address is either one of the two shapes the platform fetches or it is refused;
    which credential it can carry follows from which shape it is, and nothing else.
    """

    @staticmethod
    def understood(url: str) -> bool:
        """Whether this is an address the platform will fetch, as written."""
        text = url.strip()
        return text.startswith((SSH_PREFIX, HTTPS_PREFIX)) and " " not in text

    @staticmethod
    def folder(url: str) -> str:
        """The folder a repository gets: its own name, as written in the address.

        `git@github.com:OCA/web.git` and `https://github.com/OCA/web` both become `web`,
        so an environment's addons directory reads like the list of what it loads.
        """
        name = url.strip().removesuffix("/").removesuffix(".git").replace(":", "/").rstrip("/")
        return name.rsplit("/", maxsplit=1)[-1] or "repo"

    @staticmethod
    def takes_a_key(url: str) -> bool:
        """A key authenticates over SSH and nowhere else. An unnamed address is libgit2's."""
        return not url or url.startswith(SSH_PREFIX)

    @staticmethod
    def takes_a_token(url: str) -> bool:
        return not url or url.startswith(HTTPS_PREFIX)


class Refs:
    """The two things worth reading from what a remote lists."""

    @staticmethod
    def branches(refs: list[pygit2.remotes.RemoteHead]) -> list[str]:
        """A ref with no name is not a branch, and asking it for one raises."""
        named = [str(ref.name) for ref in refs if ref.name]
        return sorted(name.removeprefix(BRANCH_REF) for name in named if name.startswith(BRANCH_REF))

    @staticmethod
    def head(refs: list[pygit2.remotes.RemoteHead]) -> str:
        """The branch the remote points its HEAD at: what a clone would check out."""
        for ref in refs:
            if ref.name == "HEAD":
                return str(ref.symref_target or "").removeprefix(BRANCH_REF)
        return ""


def credentials(
    key: Path | None = None, token: str = "", url: str = ""
) -> pygit2.RemoteCallbacks | None:
    """What libgit2 authenticates with: an SSH key, an account token, or nothing.

    The credential has to match the transport, and that is not a nicety: offering a key
    over HTTPS raises `TypeError: invalid credential type` — a `TypeError`, not a
    `GitError`, so it is not caught where every other git failure is and it takes the
    whole job down with it. That is what made a repository that clones every day report
    "denied" and a freshly pasted key read as pending.

    So a key is offered only over SSH and a token only over HTTPS. When neither fits the
    address, nothing is offered, which is the honest answer: there is no credential for
    it here.

    The token only ever reaches this function in memory: it was sealed for this agent and
    opened when the job arrived, and it is gone when the job ends.
    """
    if key and key.exists() and Address.takes_a_key(url):
        return pygit2.RemoteCallbacks(credentials=pygit2.Keypair("git", f"{key}.pub", str(key), ""))
    if token and Address.takes_a_token(url):
        return pygit2.RemoteCallbacks(credentials=pygit2.UserPass(TOKEN_USER, token))
    return None


async def probe(url: str, keys: Sequence[Path | None] = (), token: str = "") -> RepoProbe:
    """Ask the repository, from the cheapest answer to the most privileged.

    An HTTPS address is asked with nothing first, because a public repository should never
    cost anybody a key. An SSH one cannot be asked that way — GitHub refuses a connection
    carrying no key whatever the repository's visibility — so it goes straight to the keys.
    The account token is last: it opens everything that account sees.

    Every key is tried, in the same order a checkout tries them, and for the same reason:
    a submodule can have a key of its own and still be read with the project's, which is
    what happens when the project's is the one somebody pasted into GitHub. Asking with
    one key and cloning with another meant a repository that checks out perfectly well
    reported "denied", and the screen asked for a key that was already installed.
    """
    if not Address.understood(url):
        return RepoProbe(url, RepoAccess.DENIED, UNREADABLE_ADDRESS)
    if url.startswith(HTTPS_PREFIX) and (anonymous := await ask(url)).readable:
        return msgspec.structs.replace(anonymous, access=RepoAccess.PUBLIC)
    for key in keys if url.startswith(SSH_PREFIX) else ():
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

    The refs are the answer to a second question nobody should have to type: which
    branches there are, and which of them the repository itself calls its main one.
    """
    with tempfile.TemporaryDirectory(prefix="dooservice-probe-") as scratch:
        remote = pygit2.init_repository(scratch, bare=True).remotes.create_anonymous(url)
        try:
            refs = remote.list_heads(callbacks=credentials(key, token, url))
        except (pygit2.GitError, TypeError, ValueError) as error:
            # `TypeError` entra aquí a propósito: es lo que libgit2 levanta cuando la
            # credencial no encaja con el transporte, y dejarlo salir tumbaba el trabajo
            # entero en vez de contestar por esta dirección.
            return RepoProbe(url, RepoAccess.DENIED, reason(error))
    return RepoProbe(url, RepoAccess.REACHABLE, branches=Refs.branches(refs), head=Refs.head(refs))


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
