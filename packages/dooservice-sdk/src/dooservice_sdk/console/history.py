"""What an AI agent and a person said to each other in a console, kept for that person.

A console's home lives in memory and goes with its container, and with it every
conversation: closing the tab was losing the work's context. So each person has, for each
environment, a directory on this disk with their conversations — Claude Code's and
opencode's — mounted into their consoles of that environment and into nobody else's.
Whose it is decides which one is mounted: nothing inside a console can name another's.

Logins are not kept. Both tools keep their credentials apart from their conversations,
and those stay in the console's memory and go with it.

A person's directory goes when its environment does, or after a month nobody opened it.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import time
from uuid import UUID


class ConversationHistory:
    kept_for_seconds = 30 * 24 * 60 * 60

    def __init__(self, data_dir: Path) -> None:
        self.root = data_dir / "console-history"

    def of_person(self, environment_id: str, user_id: str) -> Path | None:
        """The person's directory for this environment, made if new; none for an id that is
        not one, because a path is built from both."""
        try:
            environment, person = UUID(environment_id), UUID(user_id)
        except ValueError:
            return None
        directory = self.root / str(environment) / str(person)
        for tool in ("claude", "opencode"):
            (directory / tool).mkdir(mode=0o700, parents=True, exist_ok=True)
        for closed in (self.root, directory.parent, directory):
            closed.chmod(0o700)
        os.utime(directory)
        return directory

    def forget_environment(self, environment_id: UUID) -> None:
        shutil.rmtree(self.root / str(environment_id), ignore_errors=True)

    def forget_stale(self) -> None:
        """Every person's directory nobody opened a console with for a month."""
        if not self.root.is_dir():
            return
        oldest = time.time() - self.kept_for_seconds
        for environment in self.root.iterdir():
            for person in environment.iterdir() if environment.is_dir() else ():
                if person.stat().st_mtime < oldest:
                    shutil.rmtree(person, ignore_errors=True)
