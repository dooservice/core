"""The `.gitmodules` file of a repository, as git writes it.

Reading is dulwich's job. It is git's own configuration format and not an ini file that
looks like one: section names carry a quoted subsection, values are unquoted and may hold
a `#`, comments open with `;` as well, a backslash continues a line, and names are
case-insensitive. Hand-written parsers get the file most customers have and lose the rest,
so this asks a library that implements the format.

Writing is surgery, and deliberately not dulwich: rendering the file back drops the
customer's comments and their spacing. It is their repository, and a commit that
reformats lines nobody asked about is not one this platform gets to make.

A submodule is found by which repository it names and not by how its address was written,
because that is the customer's choice and not something to match text against.
"""

from __future__ import annotations

from io import BytesIO

from dulwich.config import ConfigFile
import msgspec

from .repo import Repo


class Submodule(msgspec.Struct, frozen=True):
    """One entry: where it lives in the repository, what it points at, and on which branch.

    Without a branch a submodule is pinned to the commit it was declared at, and
    `git submodule update --remote` has nowhere to move it to.
    """

    path:   str
    url:    str
    branch: str = ""

    @property
    def repo(self) -> Repo | None:
        return Repo.of(self.url)


class GitModules:
    @staticmethod
    def read(content: str) -> list[Submodule]:
        """Every submodule the file declares, in the order it declares them.

        A file this malformed to parse at all is read as declaring nothing: it is the
        customer's, the platform did not write it, and refusing to guess is the only
        honest answer.
        """
        try:
            parsed = ConfigFile.from_file(BytesIO(content.encode()))
        except ValueError:
            return []
        found = []
        for section in parsed.sections():
            if len(section) != 2 or section[0] != b"submodule":
                continue
            entry = {key.decode(): value.decode() for key, value in parsed.items(section)}
            if entry.get("path") and entry.get("url"):
                found.append(
                    Submodule(path=entry["path"], url=entry["url"], branch=entry.get("branch", ""))
                )
        return found

    @staticmethod
    def find(content: str, repo: Repo) -> Submodule | None:
        """The entry for this repository, however the customer wrote its address."""
        return next((one for one in GitModules.read(content) if one.repo == repo), None)

    @staticmethod
    def declaring(content: str, submodule: Submodule) -> str:
        """The file with one more entry, appended the way git writes it.

        A path already declared comes back unchanged: declaring it twice is a file git
        cannot read, and the one that counts is the one already there.
        """
        if any(one.path == submodule.path for one in GitModules.read(content)):
            return content
        head = content if not content or content.endswith("\n") else f"{content}\n"
        entry = f'{head}[submodule "{submodule.path}"]\n\tpath = {submodule.path}\n\turl = {submodule.url}\n'
        return f"{entry}\tbranch = {submodule.branch}\n" if submodule.branch else entry

    @staticmethod
    def without(content: str, path: str) -> str:
        """The file without that submodule: its whole section, not just one line.

        Found by the path inside the section and not by the name of the section, which
        git lets the customer call whatever they like — `[submodule "web"]` holding
        `path = addons/web` is an ordinary thing to find in somebody's repository, and
        matching on the header left it exactly where it was.

        A header left without its lines is a file git reads as a submodule with no url,
        which is worse than not having it at all.
        """
        kept = [lines for lines in GitModules.sections(content) if GitModules.path_in(lines) != path]
        text = "\n".join(line for lines in kept for line in lines).strip("\n")
        return f"{text}\n" if text else ""

    @staticmethod
    def sections(content: str) -> list[list[str]]:
        """The file cut into its parts: whatever comes before the first entry, then one
        list of lines per entry, each kept exactly as it was written."""
        parts: list[list[str]] = [[]]
        for line in content.splitlines():
            parts.append([]) if line.strip().startswith("[submodule ") else None
            parts[-1].append(line)
        return [lines for lines in parts if lines]

    @staticmethod
    def path_in(lines: list[str]) -> str:
        for line in lines:
            key, separator, value = line.strip().partition("=")
            if separator and key.strip() == "path":
                return value.strip()
        return ''
