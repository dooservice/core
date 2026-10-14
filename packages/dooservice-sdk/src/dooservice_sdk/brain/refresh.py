"""Reading production into the brain: the facts, what changed, and what that touches.

Runs every night in the maintenance window, after every deploy to production, and when
somebody asks. Needs no AI and spends nothing: the processes it touches are only marked,
and drafting them again is a separate job that brings an account.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from dooservice_docker import DockerClient
from dooservice_models import Environment
from dooservice_protocol import MemoryKind

from .code import ModuleCode
from .diff import FactsDiff
from .facts import FactsBuilder
from .index import BrainIndex
from .memory import BrainMemory
from .origin import ModuleOrigins
from .processes import BrainProcesses
from .production import ProductionReading
from .psql import ReadOnlyPsql
from .read_role import BrainReadRole
from .store import BrainStore
from .summary import BrainSummary


class BrainRefresh:
    def __init__(self, docker: DockerClient, projects_dir: Path) -> None:
        self.docker = docker
        self.projects_dir = projects_dir

    async def run(self, project_name: str, environment: Environment, reason: str) -> dict:
        store = BrainStore(self.projects_dir, project_name)
        addons = self.projects_dir / project_name / environment.name / "addons"
        disk = ModuleOrigins(addons).scan()
        own = {name for name, module in disk.items() if module.origin == "own"}
        code = {name: ModuleCode(addons / disk[name].path).read() for name in sorted(own)}
        database = environment.config.pg_db_name
        await BrainReadRole(self.docker, database).grant()
        reading = await ProductionReading(ReadOnlyPsql(self.docker, database)).read(list(disk))
        facts = FactsBuilder(reading, disk, code).build()

        previous = store.read(store.facts)
        read_at = datetime.now(UTC).isoformat(timespec="seconds")
        diff = FactsDiff(previous.get("facts", {}), facts)
        users = reading.rows("users")
        store.write(
            store.facts,
            {
                "read_at": read_at,
                "reason": reason,
                "commit": environment.commit or "",
                "odoo_version": environment.odoo_version,
                "facts": facts,
                "unavailable": reading.unavailable,
                "users": users[0] if users else {},
            },
        )
        if previous:
            store.keep_in_history(previous)
            store.write(store.changes, diff.document(read_at, str(previous.get("read_at", ""))))
            self.remember(store, diff, own | {name for name, module in disk.items() if module.origin == "submodule"})
        processes = BrainProcesses(store)
        if processes.mark_changed(diff.touched):
            processes.save()
        if reason == "deploy":
            BrainMemory(store).add(
                MemoryKind.DEPLOYMENT,
                commit=environment.commit or "",
                added=len(diff.added),
                changed=len(diff.changed),
                removed=len(diff.removed),
            )
        BrainIndex(store).write()
        return BrainSummary(store).build()

    @staticmethod
    def remember(store: BrainStore, diff: FactsDiff, modules: set[str]) -> None:
        memory = BrainMemory(store)
        for fact_id in diff.hand_made(modules):
            memory.add(
                MemoryKind.FACT_CHANGED, code="made_in_odoo", subject=fact_id, label=diff.after[fact_id].get("name", "")
            )
