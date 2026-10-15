"""Whether the AI's key ended up in what it wrote: it lived in the tool's environment, and
whatever the tool ran could have put it in a file. Looked for in every change of the working
copy, committed or not, before anything is committed."""

from __future__ import annotations

from pathlib import Path

from .constants import MAX_SCANNED_BYTES


class KeyLeak:
    def __init__(self, key: str) -> None:
        self.key = key.encode()

    def in_text(self, text: str) -> bool:
        return bool(self.key) and self.key in text.encode()

    def in_files(self, paths: list[Path]) -> bool:
        if not self.key:
            return False
        for path in paths:
            for found in [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file()):
                if (
                    not found.is_symlink()
                    and found.stat().st_size <= MAX_SCANNED_BYTES
                    and self.key in found.read_bytes()
                ):
                    return True
        return False
