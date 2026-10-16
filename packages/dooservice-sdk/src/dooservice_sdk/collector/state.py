"""When the collector last went round, kept beside the agent's data so a restart remembers it."""

from __future__ import annotations

from pathlib import Path

import msgspec

from .constants import CERTIFICATES_ROUND_SECONDS, ROUND_SECONDS, STATE_FILE


class CollectorState(msgspec.Struct):
    round_at: float = 0.0
    certificates_at: float = 0.0

    @classmethod
    def read(cls, data_dir: Path) -> CollectorState:
        try:
            return msgspec.json.decode((data_dir / STATE_FILE).read_bytes(), type=cls)
        except (OSError, msgspec.DecodeError):
            return cls()

    def write(self, data_dir: Path) -> None:
        path = data_dir / STATE_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        staged = path.with_suffix(".tmp")
        staged.write_bytes(msgspec.json.encode(self))
        staged.replace(path)

    def round_due(self, now: float) -> bool:
        return now - self.round_at >= ROUND_SECONDS

    def certificates_due(self, now: float) -> bool:
        return now - self.certificates_at >= CERTIFICATES_ROUND_SECONDS
