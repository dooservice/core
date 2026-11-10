"""Committing everything an agent wrote in its workspace, as the person it works for.

git runs on the host, with hooks turned off and no configuration read but the
repository's, which only gitd and git wrote.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from ..errors import WorkspaceGitFailedError, WorkspaceNothingToPublishError
from .constants import COMMITTER_EMAIL, COMMITTER_NAME, GIT_TIMEOUT_SECONDS


class WorkspaceCommit:
    def __init__(self, root: Path) -> None:
        self.root = root

    async def everything(self, message: str, author_name: str, author_email: str) -> None:
        await self.git("add", "--all")
        if not (await self.git("status", "--porcelain")).strip():
            raise WorkspaceNothingToPublishError()
        await self.git(
            "-c",
            f"user.name={COMMITTER_NAME}",
            "-c",
            f"user.email={COMMITTER_EMAIL}",
            "commit",
            "--no-verify",
            f"--author={author_name or COMMITTER_NAME} <{author_email or COMMITTER_EMAIL}>",
            "--message",
            message,
        )

    async def git(self, *arguments: str) -> str:
        process = await asyncio.create_subprocess_exec(
            "git",
            "-C",
            str(self.root),
            "-c",
            "core.hooksPath=/dev/null",
            *arguments,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env={
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "HOME": "/nonexistent",
            },
        )
        try:
            output, _ = await asyncio.wait_for(process.communicate(), GIT_TIMEOUT_SECONDS)
        except TimeoutError as late:
            process.kill()
            raise WorkspaceGitFailedError("git took too long") from late
        if process.returncode != 0:
            raise WorkspaceGitFailedError(output.decode("utf-8", errors="replace")[-300:])
        return output.decode("utf-8", errors="replace")
