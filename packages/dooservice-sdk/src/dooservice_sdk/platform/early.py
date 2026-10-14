"""Whether this server's owner asked for new platforms before everybody else.

Written by the agent when the orchestrator says so, read by the root updater. Trusting it
costs little: all it can do is make this server take a signed platform sooner.
"""

from __future__ import annotations

from pathlib import Path

from .constants import EARLY_FILE


class EarlyUpdates:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / EARLY_FILE

    def enabled(self) -> bool:
        return self.path.is_file() and not self.path.is_symlink()

    def set(self, enabled: bool) -> None:
        if not enabled:
            self.path.unlink(missing_ok=True)
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("early\n")
