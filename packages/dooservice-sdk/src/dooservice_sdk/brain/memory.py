"""What was decided and what happened in a project, one line each, oldest first.

Kept as JSON lines so writing one is appending one. What the platform writes on its own
carries a code and its subject, and is put in words by whoever shows it, in their
language; what a person writes keeps their words.
"""

from __future__ import annotations

from datetime import UTC, datetime
import json

from dooservice_protocol import NOTE_MAX_CHARACTERS

from .constants import MEMORY_ENTRIES_SHOWN
from .store import BrainStore


class BrainMemory:
    def __init__(self, store: BrainStore) -> None:
        self.store = store

    def add(self, kind: str, **entry: object) -> dict:
        line = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "kind": kind, **entry}
        self.store.memory.parent.mkdir(parents=True, exist_ok=True)
        with self.store.memory.open("a") as memory:
            memory.write(json.dumps(line, ensure_ascii=False) + "\n")
        return line

    def note(self, kind: str, text: str, author: str) -> dict:
        return self.add(kind, text=text.strip()[:NOTE_MAX_CHARACTERS], author=author)

    def entries(self, newest_first: bool = True) -> list[dict]:
        try:
            lines = self.store.memory.read_text().splitlines()
        except OSError:
            return []
        entries = []
        for line in lines:
            try:
                entries.append(json.loads(line))
            except ValueError:
                continue
        entries = entries[-MEMORY_ENTRIES_SHOWN:]
        return list(reversed(entries)) if newest_first else entries
