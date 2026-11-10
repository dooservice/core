"""Reading and writing an agent's workspace, and nothing outside it.

Every path is relative to the workspace and checked part by part: no `..`, no `.git`, no
symbolic link on the way, and nothing written inside a submodule, which is a repository of
its own. Only this agent writes here, so git, run later on the host, finds nothing in
`.git` it did not put there itself.
"""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath

from ..errors import WorkspaceFileTooLargeError, WorkspacePathRefusedError
from .constants import GIT_DIR, MAX_FILE_BYTES, MAX_LISTED, SNIFF_BYTES


class WorkspaceFiles:
    def __init__(self, root: Path) -> None:
        self.root = root

    def listing(self, prefix: str = "") -> dict:
        start = self.inside(prefix) if prefix else self.root
        found: list[str] = []
        for folder, folders, files in os.walk(start):
            folders[:] = sorted(name for name in folders if name != GIT_DIR)
            for name in sorted(files):
                found.append(Path(folder, name).relative_to(self.root).as_posix())
                if len(found) >= MAX_LISTED:
                    return {"files": found, "truncated": True}
        return {"files": found, "truncated": False}

    def read(self, path: str) -> dict:
        target = self.inside(path)
        if not target.is_file():
            raise WorkspacePathRefusedError(path, "no such file")
        size = target.stat().st_size
        if size > MAX_FILE_BYTES:
            raise WorkspaceFileTooLargeError(path, MAX_FILE_BYTES)
        data = target.read_bytes()
        if b"\0" in data[:SNIFF_BYTES]:
            return {"path": path, "binary": True, "size": size}
        return {"path": path, "content": data.decode("utf-8", errors="replace"), "size": size}

    def write(self, path: str, content: str) -> dict:
        target = self.inside(path)
        self.outside_submodules(target)
        data = content.encode("utf-8")
        if len(data) > MAX_FILE_BYTES:
            raise WorkspaceFileTooLargeError(path, MAX_FILE_BYTES)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return {"path": path, "written": len(data)}

    def delete(self, path: str) -> dict:
        target = self.inside(path)
        self.outside_submodules(target)
        if not target.is_file():
            raise WorkspacePathRefusedError(path, "no such file")
        target.unlink()
        return {"path": path, "deleted": True}

    def inside(self, path: str) -> Path:
        """`path` in the workspace, refused when any part of it could lead elsewhere."""
        relative = PurePosixPath(path)
        if not path or relative.is_absolute() or any(part in ("..", GIT_DIR, "") for part in relative.parts):
            raise WorkspacePathRefusedError(path, "not a path inside the workspace")
        current = self.root
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise WorkspacePathRefusedError(path, "it goes through a symbolic link")
        return current

    def outside_submodules(self, target: Path) -> None:
        for folder in target.relative_to(self.root).parents:
            if folder.parts and (self.root / folder / GIT_DIR).exists():
                raise WorkspacePathRefusedError(
                    target.relative_to(self.root).as_posix(), "it is inside a submodule, a repository of its own"
                )
