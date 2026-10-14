"""Folders named after projects and environments, kept under the folder they belong to."""

from __future__ import annotations

from pathlib import Path
from string import ascii_lowercase, digits

from dooservice_models import InvalidNameError

NAME_CHARACTERS = frozenset(ascii_lowercase + digits + "-")
NAME_MAX_LENGTH = 63


class SafePaths:
    """Names and folders that stay where they belong."""

    @staticmethod
    def ensure_valid_name(name: str) -> str:
        """A name that is a DNS label, so also one plain folder and container name."""
        if (
            not name
            or len(name) > NAME_MAX_LENGTH
            or not set(name) <= NAME_CHARACTERS
            or "--" in name
            or name.startswith("-")
            or name.endswith("-")
        ):
            raise InvalidNameError(name)
        return name

    @staticmethod
    def folder_within(root: Path, *names: str) -> Path:
        """The folder `root/names...`, refused when any name would climb out of `root`.

        Deleting goes through here: a name like `..` or `a/../../etc` must never reach
        `rmtree`. Older names that predate the pattern are still accepted as long as
        each one is a single plain folder.
        """
        for name in names:
            if not name or name in {".", ".."} or "/" in name or "\\" in name or "\x00" in name:
                raise InvalidNameError(name)
        base = root.resolve()
        target = base.joinpath(*names).resolve()
        if target == base or base not in target.parents:
            raise InvalidNameError("/".join(names))
        return target
