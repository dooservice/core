"""An `odoo.conf` read and replaced by the agent, in a folder an Odoo may have written to.

The agent and the containers share a uid, and containers made before the folder was mounted
read only can still write there. A link left in it must not take the agent's reads or
writes anywhere else, so neither follows one, and the staged file has a name nobody can guess.
"""

from __future__ import annotations

import os
from pathlib import Path
import stat
import tempfile

from .constants import ODOO_CONF_MODE


class ConfFile:
    @staticmethod
    def present(path: Path) -> bool:
        """Whether it is a regular file itself, not a link to one."""
        try:
            return stat.S_ISREG(path.lstat().st_mode)
        except OSError:
            return False

    @staticmethod
    def text(path: Path) -> str:
        """Non-blocking so a pipe left in its place fails here instead of hanging the agent."""
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, encoding="utf-8") as opened:
            if not stat.S_ISREG(os.fstat(opened.fileno()).st_mode):
                raise OSError(f"{path} is not a regular file")
            return opened.read()

    @staticmethod
    def replace(path: Path, text: str) -> None:
        """Atomic, and a link at `path` is replaced rather than written through."""
        mode = stat.S_IMODE(path.lstat().st_mode) if ConfFile.present(path) else ODOO_CONF_MODE
        descriptor, staged = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as opened:
                os.fchmod(opened.fileno(), mode)
                opened.write(text)
            os.replace(staged, path)
        except BaseException:
            Path(staged).unlink(missing_ok=True)
            raise
