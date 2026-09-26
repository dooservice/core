"""What can be read off a repository address without asking anybody.

This lived twice: once in the orchestrator, to decide what to store and show, and once in
the agent's SDK, to decide what to fetch with. Two implementations of the same rules, in
repositories that are versioned apart — so a rule corrected on one side went on being
wrong on the other, and the difference only showed up on a customer's server.

It belongs here because both sides already depend on the protocol, and because these are
not two different questions: what the platform stores and what it fetches with have to be
the same address or the credential does not fit it.

An address is either one of the two shapes the platform fetches or it is refused. Nothing
is repaired: an address nobody typed is an address nobody meant.
"""

from __future__ import annotations

import hashlib

SSH_PREFIX = "git@"
HTTPS_PREFIX = "https://"


class Address:
    """The two shapes of one repository, and which credential each of them carries.

    They are not interchangeable, and that is the whole point: a deploy key authenticates
    over SSH and nowhere else, an account token over HTTPS and nowhere else, and GitHub
    refuses an SSH connection carrying no key even for a public repository. So the shape
    is not a preference somebody expresses — it follows from what opens the repository.
    """

    @staticmethod
    def understood(url: str) -> bool:
        """Whether this is an address the platform will fetch, as written."""
        text = url.strip()
        return text.startswith((SSH_PREFIX, HTTPS_PREFIX)) and " " not in text

    @staticmethod
    def bare(url: str) -> str:
        """The address without the noise that means nothing: a trailing slash or `.git`."""
        return url.strip().removesuffix("/").removesuffix(".git")

    @staticmethod
    def name(url: str) -> str:
        """`odoo/enterprise`, from `git@github.com:odoo/enterprise.git` or its HTTPS form."""
        text = Address.bare(url)
        if text.startswith(SSH_PREFIX):
            return text.partition(":")[2]
        if text.startswith(HTTPS_PREFIX):
            return "/".join(text.removeprefix(HTTPS_PREFIX).split("/")[1:])
        return text

    @staticmethod
    def folder(url: str) -> str:
        """The folder a repository gets: its own name, as written in the address.

        `git@github.com:OCA/web.git` and `https://github.com/OCA/web` both become `web`,
        so an environment's addons directory reads like the list of what it loads.
        """
        text = Address.bare(url).replace(":", "/").rstrip("/")
        return text.rsplit("/", maxsplit=1)[-1] or "repo"

    @staticmethod
    def slug(url: str) -> str:
        """A directory name for this repository: readable where it can be, unique always."""
        readable = "".join(
            letter if letter.isalnum() else "-" for letter in Address.name(url).lower()
        ).strip("-")[:40]
        short = hashlib.sha256(url.encode()).hexdigest()[:8]
        return f"{readable}-{short}" if readable else short

    @staticmethod
    def as_https(url: str) -> str:
        """The HTTPS form, or nothing if this address has no second shape."""
        text = Address.bare(url)
        if text.startswith(HTTPS_PREFIX):
            return text
        host, _, path = text.removeprefix(SSH_PREFIX).partition(":")
        return f"{HTTPS_PREFIX}{host}/{path}" if host and path else ""

    @staticmethod
    def as_ssh(url: str) -> str:
        """The SSH form, or nothing if this address has no second shape."""
        text = Address.bare(url)
        if text.startswith(SSH_PREFIX):
            return f"{text}.git"
        host, _, path = text.removeprefix(HTTPS_PREFIX).partition("/")
        return f"{SSH_PREFIX}{host}:{path}.git" if host and path else ""

    @staticmethod
    def both(url: str) -> list[str]:
        """The addresses worth asking about, without repeating one."""
        return [form for form in dict.fromkeys([Address.as_https(url), Address.as_ssh(url)]) if form]

    @staticmethod
    def takes_a_key(url: str) -> bool:
        """A key authenticates over SSH and nowhere else. An unnamed address is libgit2's."""
        return not url or url.startswith(SSH_PREFIX)

    @staticmethod
    def takes_a_token(url: str) -> bool:
        return not url or url.startswith(HTTPS_PREFIX)
