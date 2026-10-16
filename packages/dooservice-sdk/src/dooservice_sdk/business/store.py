"""Where a project's reading is kept: a folder beside its environments, on its own server.

Plain JSON files a person can read, written whole and swapped in, so a reader never sees
half a file. The last readings of the facts stay beside the current one, enough to say
what changed and little enough not to grow without end. The forms and the tickets live in
the orchestrator; only what is read from this server stays here.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from ..paths import SafePaths
from .constants import BUSINESS_DIRNAME, HISTORY_KEPT, RESTART_PENDING_FILE, TEST_COPY_FILE


class BusinessStore:
    def __init__(self, projects_dir: Path, project_name: str) -> None:
        self.root = SafePaths.folder_within(projects_dir, project_name, BUSINESS_DIRNAME)

    @property
    def facts(self) -> Path:
        return self.root / "facts.json"

    @property
    def changes(self) -> Path:
        return self.root / "changes.json"

    @property
    def reading(self) -> Path:
        return self.root / "reading.json"

    @property
    def test_copy(self) -> Path:
        return self.root / TEST_COPY_FILE

    @property
    def restart_pending(self) -> Path:
        return self.root / RESTART_PENDING_FILE

    @property
    def index(self) -> Path:
        return self.root / "index.md"

    @property
    def history(self) -> Path:
        return self.root / "history"

    def read(self, path: Path, empty: dict | None = None) -> dict:
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            return dict(empty or {})

    def write(self, path: Path, document: dict) -> None:
        self.write_text(path, json.dumps(document, ensure_ascii=False, indent=1, sort_keys=True))

    def write_text(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        staged = path.with_name(f".{path.name}.tmp")
        staged.write_text(text)
        os.replace(staged, path)

    def keep_in_history(self, document: dict) -> None:
        """The reading that is about to be replaced, kept under its own time."""
        if not document:
            return
        stamp = str(document.get("read_at", "unknown")).replace(":", "-")
        self.write(self.history / f"{stamp}.json", document)
        kept = sorted(self.history.glob("*.json"))
        for old in kept[:-HISTORY_KEPT]:
            old.unlink(missing_ok=True)
