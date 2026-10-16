"""Folders of projects and environments nobody owns, and the console history of environments gone."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import time

from dooservice_protocol import LeftoverKind, Removed

from .constants import MINIMUM_AGE_SECONDS
from .owners import Owners


class FolderLeftovers:
    def __init__(self, projects_dir: Path, history_dir: Path) -> None:
        self.projects_dir = projects_dir
        self.history_dir = history_dir

    async def collect(self, owners: Owners) -> list[Removed]:
        removed: list[Removed] = []
        for project in self.children(self.projects_dir):
            if project.name not in owners.project_names:
                if self.settled(project):
                    removed.append(self.remove(project, f"projects/{project.name}"))
                continue
            for environment in self.children(project):
                if not owners.owns_folder(project.name, environment.name) and self.settled(environment):
                    removed.append(self.remove(environment, f"projects/{project.name}/{environment.name}"))
        for history in self.children(self.history_dir):
            if owners.hex_of(history.name) not in owners.environment_ids and self.settled(history):
                removed.append(self.remove(history, f"console-history/{history.name}"))
        return removed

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
