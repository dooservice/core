"""What a case keeps on the server it runs on.

One directory per case, mounted into each of its runners. The runner keeps the full
conversation there — tool results included, which is business data — and the table of
placeholders it swapped personal data for. Neither ever leaves this server. The agent
keeps the one number it must not lose: how far the case's events have counted, so that a
new turn, or a restarted agent, does not reuse a sequence number the orchestrator has
already stored.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil

from dooservice_models.constants import CASE_MASK_FILE, CASE_STATE_FILE, CASE_TURN_FILE

PLACEHOLDER = re.compile(r"«[A-Z][A-Z_]*_\d+»")


class CaseDirectory:
    def __init__(self, path: Path) -> None:
        self.path = path

    def create(self) -> None:
        self.path.mkdir(mode=0o700, parents=True, exist_ok=True)

    def next_seq(self) -> int:
        state_file = self.path / CASE_STATE_FILE
        state = json.loads(state_file.read_text()) if state_file.exists() else {}
        seq = int(state.get("seq", 0)) + 1
        self.write_private(CASE_STATE_FILE, json.dumps({"seq": seq}))
        return seq

    def hand_over(self, turn: dict) -> None:
        """The turn, for the runner to read and delete: it carries the organisation's key."""
        self.write_private(CASE_TURN_FILE, json.dumps(turn))

    def take_back(self) -> None:
        (self.path / CASE_TURN_FILE).unlink(missing_ok=True)

    def reveal(self, texts: list[str]) -> list[str]:
        mask_file = self.path / CASE_MASK_FILE
        values: dict[str, str] = json.loads(mask_file.read_text()) if mask_file.exists() else {}
        return [PLACEHOLDER.sub(lambda match: values.get(match.group(0), match.group(0)), text) for text in texts]

    def remove(self) -> None:
        shutil.rmtree(self.path, ignore_errors=True)

    def write_private(self, name: str, content: str) -> None:
        target = self.path / name
        pending = self.path / f".{name}.pending"
        descriptor = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w") as handle:
            handle.write(content)
        pending.replace(target)
