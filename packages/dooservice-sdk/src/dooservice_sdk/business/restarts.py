"""A production that must restart to read its odoo.conf, and waits for the window to do it.

The assistant's key is read by Odoo only when it starts. Asked for the window, the
configure job leaves a mark beside the project's reading; the nightly round honours it
before reading, and takes the mark away.
"""

from __future__ import annotations

from pathlib import Path

from dooservice_models import Environment

from ..environments.service import EnvironmentService
from .store import BusinessStore


class PendingRestart:
    def __init__(self, environments: EnvironmentService, projects_dir: Path) -> None:
        self.environments = environments
        self.projects_dir = projects_dir

    def mark(self, project_name: str) -> None:
        store = BusinessStore(self.projects_dir, project_name)
        store.write_text(store.restart_pending, "")

    def pending(self, project_name: str) -> bool:
        return BusinessStore(self.projects_dir, project_name).restart_pending.exists()

    async def honour(self, project_name: str, environment: Environment) -> bool:
        store = BusinessStore(self.projects_dir, project_name)
        if not store.restart_pending.exists():
            return False
        container = await self.environments.live_container(environment)
        if container:
            await self.environments.docker.restart_container(container)
        store.restart_pending.unlink(missing_ok=True)
        return bool(container)
