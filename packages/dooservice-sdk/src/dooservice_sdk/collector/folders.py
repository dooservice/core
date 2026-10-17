"""Folders of environments nobody owns, and the console history of environments gone.

Only a folder that is an environment the platform made goes: one with its `odoo.conf`
where every environment keeps it. A project's own folder, its deploy keys, the keys of its
submodules and anything somebody put beside them are never taken, whatever their name.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import time

from dooservice_protocol import LeftoverKind, Removed

from .constants import ENVIRONMENT_MARKER, MINIMUM_AGE_SECONDS
from .owners import Owners


class FolderLeftovers:
    def __init__(self, projects_dir: Path, history_dir: Path) -> None:
        self.projects_dir = projects_dir
        self.history_dir = history_dir

    async def collect(self, owners: Owners) -> list[Removed]:
        removed: list[Removed] = []
        for project in self.children(self.projects_dir):
            for environment in self.children(project):
                if self.leftover(owners, project.name, environment):
                    removed.append(self.remove(environment, f"projects/{project.name}/{environment.name}"))
        for history in self.children(self.history_dir):
            owner = owners.hex_of(history.name)
            if owner and owner not in owners.environment_ids and self.settled(history):
                removed.append(self.remove(history, f"console-history/{history.name}"))
        return removed

    def leftover(self, owners: Owners, project: str, folder: Path) -> bool:
        return (
            (folder / ENVIRONMENT_MARKER).is_file()
            and not owners.owns_folder(project, folder.name)
            and self.settled(folder)
        )

    @staticmethod
    def children(folder: Path) -> list[Path]:
        """Folders inside, never a link, which could lead out."""
        if not folder.is_dir():
            return []
        return [child for child in folder.iterdir() if child.is_dir() and not child.is_symlink()]

    @staticmethod
    def settled(folder: Path) -> bool:
        """Untouched for long enough: one being filled right now is not a leftover."""
        return folder.stat().st_mtime < time.time() - MINIMUM_AGE_SECONDS

    @staticmethod
    def remove(folder: Path, name: str) -> Removed:
        size = sum((Path(root) / file).lstat().st_size for root, _, files in os.walk(folder) for file in files)
        shutil.rmtree(folder, ignore_errors=True)
        return Removed(kind=LeftoverKind.FOLDER, name=name, freed_bytes=size)
