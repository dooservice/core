"""Which repository an address names, and which address to reach a repository at.

A repository written `git@github.com:OCA/web.git` and one written
`https://github.com/OCA/web` are the same repository. Treating the two strings as two
things gave two rows, two deploy keys and two clones of one repository, and made every
lookup convert to the right shape first — where forgetting to returned "not found"
instead of raising. So this is the identity: it is what gets stored and compared.

SSH or HTTPS is not identity, it is transport, and it follows from the credential: a
deploy key authenticates over SSH and nowhere else, an account token over HTTPS and
nowhere else. So the address is built when the repository is fetched and nowhere else.

Reading the two shapes apart is not this module's work: the standard library reads a URL
and dulwich reads git's scp-like form. What is left is having the three parts, and an
address that does not name all three is not a repository. That is also where `file://`,
`ext::` and a pasted web page stop, with no list of forbidden things to keep up to date:
none of them names both a host and a repository, so none of them parses.

Nothing else is refused here. An address that parses and then cannot be fetched is
answered by the repository itself, and "not found" from GitHub tells whoever pasted it
more than a rule of ours would.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from dulwich.client import parse_rsync_url
import msgspec


class Repo(msgspec.Struct, frozen=True):
    """One repository, whoever wrote its address and however they wrote it.

    Lowercased, because the platform speaks to GitHub and GitHub does not tell `OCA/web`
    from `oca/web`. What a screen shows is kept separately, as it was written.
    """

    host:  str
    owner: str
    name:  str

    @staticmethod
    def of(url: str) -> Repo | None:
        """The repository this address names, or nothing if it names none."""
        text = url.strip().removesuffix("/").removesuffix(".git")
        try:
            host, path = Repo.split(text)
        except ValueError:
            return None
        owner, _, name = path.partition("/")
        if not (host and owner and name) or "/" in name:
            return None
        return Repo(host=host.lower(), owner=owner.lower(), name=name.lower())

    @staticmethod
    def split(text: str) -> tuple[str, str]:
        """Host and path, read by whoever knows the shape it is written in."""
        if text.startswith("git@"):
            _, host, path = parse_rsync_url(text)
            return host, path
        read = urlsplit(text)
        return (read.netloc, read.path.lstrip("/")) if read.scheme == "https" else ("", "")

    @staticmethod
    def same(one: str, other: str) -> bool:
        """Whether two addresses name the same repository, however each was written.

        A submodule's address is read out of the customer's `.gitmodules`, in whatever
        shape they wrote it there; the one asked for comes from the platform. Comparing
        the strings matched nothing whenever those two disagreed, and a sync of one
        repository then did nothing at all, silently.
        """
        named = Repo.of(one)
        return named == Repo.of(other) if named else one == other

    @property
    def path(self) -> str:
        """`oca/web`: what an API that already knows the host asks for."""
        return f"{self.owner}/{self.name}"

    @property
    def https(self) -> str:
        """What is stored and compared, and the one a browser can open.

        Anonymous reads and account tokens both go over HTTPS, so this doubles as the
        canonical form: one repository, one value, whoever wrote the address.
        """
        return f"https://{self.host}/{self.path}"

    @property
    def ssh(self) -> str:
        """Read with a deploy key."""
        return f"git@{self.host}:{self.path}.git"

    @property
    def folder(self) -> str:
        """So an addons directory reads like the list of what it loads."""
        return self.name

    @property
    def slug(self) -> str:
        """The directory a repository checked out beside the code gets.

        Its whole identity, because that is what makes it unique: `OCA/web` and
        `acme/web` are two repositories, and named after the repository alone they would
        be one directory checking the other out.

        Down to letters and digits, because this name ends up inside Odoo's `addons_path`
        — a list separated by commas, where a comma in a directory name is a config file
        that means something else.
        """
        whole = f"{self.host}-{self.owner}-{self.name}"
        return "".join(letter if letter.isalnum() else "-" for letter in whole).strip("-")
