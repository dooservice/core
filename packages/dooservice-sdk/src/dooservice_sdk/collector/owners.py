"""Whose things are still on this server: what its database holds and what the orchestrator does.

Something goes only when neither knows its owner. The orchestrator may know an environment
this server's database lost, and this database one the orchestrator forgot: either keeps it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

from dooservice_db_agent import EnvironmentRepository, ProjectRepository
from dooservice_protocol import CollectorWanted

from ..status.addresses import EnvironmentAddresses
from .constants import SHORT_ID_LENGTH


@dataclass
class Owners:
    environment_ids: set[str] = field(default_factory=set)
    project_names: set[str] = field(default_factory=set)
    folders: set[tuple[str, str]] = field(default_factory=set)
    hostnames: set[str] = field(default_factory=set)
    sessions: set[str] = field(default_factory=set)
    held_ids: set[str] = field(default_factory=set)
    local_ids: set[str] = field(default_factory=set)

    @classmethod
    async def gather(cls, wanted: CollectorWanted, consoles_dir: Path, own_hostnames: list[str]) -> Owners:
        owners = cls()
        projects = {project.id: project.name for project in await ProjectRepository.list_all()}
        owners.project_names = set(projects.values()) | set(wanted.project_names)
        for environment in await EnvironmentRepository.list_all():
            owners.environment_ids.add(environment.id.hex)
            owners.local_ids.add(str(environment.id))
            owners.folders.add((projects.get(environment.project_id, ""), environment.name))
            owners.hostnames.update(EnvironmentAddresses.of(environment))
        for raw in wanted.environment_ids:
            hexed = cls.hex_of(raw)
            if hexed and hexed not in owners.environment_ids:
                owners.held_ids.add(hexed)
            owners.environment_ids.add(hexed)
        owners.hostnames.update(name.lower() for name in [*wanted.hostnames, *own_hostnames] if name)
        if consoles_dir.is_dir():
            owners.sessions = {path.name.lower() for path in consoles_dir.iterdir()}
        return owners

    @staticmethod
    def hex_of(raw: str) -> str:
        try:
            return UUID(raw).hex
        except ValueError:
            return ""

    @property
    def shorts(self) -> set[str]:
        return {hexed[:SHORT_ID_LENGTH] for hexed in self.environment_ids}

    def owns_folder(self, project: str, name: str) -> bool:
        """A production environment's folder is named after its project, and is kept while the
        project is; one the orchestrator holds and this server forgot keeps every folder whose
        name ends with the first four hex of its id."""
        if (project, name) in self.folders or name == project:
            return True
        return any(name.endswith(f"-{hexed[:4]}") for hexed in self.held_ids)

    def owns_hostname(self, hostname: str) -> bool:
        return hostname in self.hostnames
