"""Folders named after projects and environments, kept under the folder they belong to."""

from __future__ import annotations

from pathlib import Path
import re

from dooservice_models import InvalidNameError

NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NAME_MAX_LENGTH = 63


def ensure_valid_name(name: str) -> str:
    """A name that is a DNS label, so also one plain folder and container name."""
    if len(name) > NAME_MAX_LENGTH or not NAME_PATTERN.match(name):
        raise InvalidNameError(name)
    return name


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
