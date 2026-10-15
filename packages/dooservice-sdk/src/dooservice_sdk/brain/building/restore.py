"""The adopted code put back where the AI left its markers, exactly as it was written by hand.

Each marker must be found, only in XML, where the original goes in as escaped text; a
marker missing, one left in another file, or one nobody gave out fails the build. The
code itself is never rewritten: what goes back is the value read from the environment.
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from .constants import CODE_MARKER_PREFIX, MARKER_FILES
from .details import AdoptedCode
from .session import StepResult


class AdoptedCodeRestore:
    def __init__(self, module_dir: Path, originals: dict[str, AdoptedCode]) -> None:
        self.module_dir = module_dir
        self.originals = originals

    def files(self) -> list[Path]:
        return sorted(path for path in self.module_dir.rglob("*") if path.is_file())

    def run(self) -> StepResult:
        if not self.originals:
            return StepResult(True, "")
        found: set[str] = set()
        problems: list[str] = []
        for path in self.files():
            text = path.read_text(errors="replace")
            if CODE_MARKER_PREFIX not in text:
                continue
            if path.suffix not in MARKER_FILES:
                problems.append(f"a marker is in {path.name}, which is not XML")
                continue
            for marker, code in self.originals.items():
                if marker in text:
                    found.add(marker)
                    text = text.replace(marker, escape(code.value))
            if CODE_MARKER_PREFIX in text:
                problems.append(f"{path.name} keeps a marker that was never given out")
            path.write_text(text)
        missing = sorted(set(self.originals) - found)
        problems += [f"{marker} was not left in the module" for marker in missing]
        return StepResult(not problems, "; ".join(problems))
