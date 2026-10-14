"""Putting the bridge's runtime on disk, where Docker can mount it from.

The payload and its verbs are source files that run *inside* the environment's own image,
so they are data here, not code: nothing in this process imports them. Docker mounts them
from a directory on the host, which is the part that broke — the agent ships as a single
binary, and the directory the source would have lived in does not exist on a customer's
server. A mount of a path that is not there is not an error either: Docker creates it
empty, the container starts, and python reports a missing file from inside.

So they are written out to a directory the agent owns, once, and refreshed whenever the
agent's own copy differs from what is on disk. That works the same whether the agent runs
from a checkout or from a binary, and it survives an upgrade: a new agent writes its new
payload over the old one the first time it opens a bridge.
"""

from __future__ import annotations

from importlib import resources
from pathlib import Path

RUNTIME_FILES = ("payload.py", "verbs.py")
RUNTIME_PACKAGE = "dooservice_sdk.bridge.runtime"


class BridgeRuntime:
    """The program a bridge runs, written where its container mounts it."""

    @staticmethod
    def materialize(target: Path) -> str:
        """Write the runtime into `target` and return it, ready to be mounted read only."""
        target.mkdir(parents=True, exist_ok=True)
        source = resources.files(RUNTIME_PACKAGE)
        for name in RUNTIME_FILES:
            wanted = (source / name).read_text()
            destination = target / name
            if not destination.exists() or destination.read_text() != wanted:
                destination.write_text(wanted)
                destination.chmod(0o644)
        return str(target)
