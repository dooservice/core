"""The built module committed in the working copy, signed as Dooservice, for `code.publish`.

Run with the git CLI once the copy is taken back and sealed, with hooks turned off: a
build never runs what the repository's config names.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from .constants import AUTHOR_EMAIL, AUTHOR_NAME
from .leak import KeyLeak


class BuildCommit:
    def __init__(self, addons_dir: Path) -> None:
        self.addons_dir = addons_dir

    async def git(self, *args: str) -> tuple[int, str]:
        process = await asyncio.create_subprocess_exec(
            "git",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            f"user.name={AUTHOR_NAME}",
            "-c",
            f"user.email={AUTHOR_EMAIL}",
            *args,
            cwd=self.addons_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        output, _ = await process.communicate()
        return process.returncode or 0, output.decode(errors="replace").strip()

    async def changed(self) -> tuple[str, list[Path]]:
        """Every change of the copy: the diff of what git tracks, and the files it does not."""
        _, diff = await self.git("diff", "HEAD")
        _, untracked = await self.git("ls-files", "--others", "--exclude-standard", "-z")
        return diff, [self.addons_dir / name for name in untracked.split("\0") if name]

    async def leaks(self, leak: KeyLeak, module_dir: Path) -> bool:
        diff, untracked = await self.changed()
        return leak.in_text(diff) or leak.in_files([module_dir, *untracked])

    async def make(self, module_dir: Path, subject: str) -> str:
        """The new commit's hash; empty when nothing could be committed."""
        added, _ = await self.git("add", "--", str(module_dir.relative_to(self.addons_dir)))
        committed, _ = await self.git("commit", "--no-verify", "-m", subject)
        if added or committed:
            return ""
        _, sha = await self.git("rev-parse", "HEAD")
        return sha
