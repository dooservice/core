"""Which modules on disk are the customer's own and which came in as submodules.

Read from the environment's checkout: a folder holding a manifest is a module; it is a
submodule's when it sits under a path `.gitmodules` declares, and then it carries the
repository it comes from; it is the customer's own otherwise. A module installed but on no disk is Odoo's.
"""

from __future__ import annotations

from pathlib import Path

from dooservice_git.gitmodules import GitModules, Submodule
import msgspec

from ..environments.constants import MANIFESTS
from .constants import SKIPPED_PARTS


class DiskModule(msgspec.Struct, frozen=True):
    name: str
    path: str
    origin: str
    submodule: str = ""
    repository: str = ""


class ModuleOrigins:
    def __init__(self, addons_dir: Path) -> None:
        self.addons_dir = addons_dir

    def submodules(self) -> list[Submodule]:
        try:
            content = (self.addons_dir / ".gitmodules").read_text()
        except OSError:
            return []
        return [entry for entry in GitModules.read(content) if entry.path.strip("/")]

    @staticmethod
    def repository(submodule: Submodule) -> str:
        repo = submodule.repo
        return f"{repo.host}/{repo.owner}/{repo.name}" if repo else submodule.url

    def scan(self) -> dict[str, DiskModule]:
        if not self.addons_dir.is_dir():
            return {}
        submodules = {entry.path.strip("/"): entry for entry in self.submodules()}
        found: dict[str, DiskModule] = {}
        for manifest_name in MANIFESTS:
            for manifest in self.addons_dir.rglob(manifest_name):
                relative = manifest.parent.relative_to(self.addons_dir)
                if SKIPPED_PARTS & set(relative.parts):
                    continue
                path = relative.as_posix()
                owner = next((sub for sub in submodules if path == sub or path.startswith(sub + "/")), "")
                name = manifest.parent.name
                repository = self.repository(submodules[owner]) if owner else ""
                found.setdefault(name, DiskModule(name, path, "submodule" if owner else "own", owner, repository))
        return found
