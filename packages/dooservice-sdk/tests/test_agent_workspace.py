"""An AI agent works on a project's code in a workspace of its own: it reads and writes only
inside it, never in `.git`, through a link or in a submodule, and its commit names the
person it works for as the author."""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

from dooservice_sdk.errors import WorkspaceNothingToPublishError, WorkspacePathRefusedError
from dooservice_sdk.workspaces.commits import WorkspaceCommit
from dooservice_sdk.workspaces.files import WorkspaceFiles


def repository(root: Path) -> Path:
    for command in (
        ["init", "-q"],
        ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "base"],
    ):
        subprocess.run(["git", "-C", str(root), *command], check=True)
    return root


def test_an_agent_reads_and_writes_only_inside_its_workspace(tmp_path: Path) -> None:
    files = WorkspaceFiles(repository(tmp_path))
    files.write("addons/shop/models.py", "x = 1\n")
    assert files.read("addons/shop/models.py")["content"] == "x = 1\n"
    assert files.listing()["files"] == ["addons/shop/models.py"]

    (tmp_path / "elsewhere").symlink_to("/etc")
    (tmp_path / "vendor" / "lib").mkdir(parents=True)
    (tmp_path / "vendor" / "lib" / ".git").write_text("gitdir: ../../.git/modules/lib\n")
    for refused in ("../outside.py", ".git/config", "elsewhere/passwd", "/etc/passwd", "vendor/lib/x.py"):
        with pytest.raises(WorkspacePathRefusedError):
            files.write(refused, "no")


async def test_the_commit_names_the_person_and_nothing_changed_is_refused(tmp_path: Path) -> None:
    root = repository(tmp_path)
    WorkspaceFiles(root).write("README.md", "hello\n")
    await WorkspaceCommit(root).everything("Add a readme", "Ana Pérez", "ana@example.com")
    author = subprocess.run(
        ["git", "-C", str(root), "log", "-1", "--format=%an <%ae>|%cn"], capture_output=True, text=True, check=True
    )
    assert author.stdout.strip() == "Ana Pérez <ana@example.com>|Dooservice"
    with pytest.raises(WorkspaceNothingToPublishError):
        await WorkspaceCommit(root).everything("Again", "Ana Pérez", "ana@example.com")
