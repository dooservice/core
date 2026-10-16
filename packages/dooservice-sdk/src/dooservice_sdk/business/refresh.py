"""Reading production into the business layer: the facts, what changed, and what the panel shows.

Runs every night in the maintenance window, after every deploy to production, and when
somebody asks. Needs no AI and spends nothing: it reads configuration and counts, builds
the reading per area, and keeps the earlier facts to say what changed.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
import time

import msgspec

from dooservice_docker import DockerClient
from dooservice_models import Environment
from dooservice_protocol import ReadingResult

from .areas import AreaFacts
from .code import ModuleCode
from .diff import FactsDiff
from .facts import FactsBuilder
from .index import ReadingIndex
from .origin import ModuleOrigins
from .production import ProductionReading
from .psql import ReadOnlyPsql
from .read_role import ReadingRole
from .store import BusinessStore


class ReadingRefresh:
    def __init__(self, docker: DockerClient, projects_dir: Path) -> None:
        self.docker = docker
        self.projects_dir = projects_dir

    async def run(self, project_name: str, environment: Environment, reason: str) -> ReadingResult:
        started = time.monotonic()
        store = BusinessStore(self.projects_dir, project_name)
        addons = self.projects_dir / project_name / environment.name / "addons"
        disk = ModuleOrigins(addons).scan()
        own = {name for name, module in disk.items() if module.origin == "own"}
        code = {name: ModuleCode(addons / disk[name].path).read() for name in sorted(own)}
        database = environment.config.pg_db_name
        await ReadingRole(self.docker, database).grant()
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
        result = self.result(facts, reading, environment, read_at, diff if previous else None, started)
        store.write(store.reading, msgspec.to_builtins(result))
        ReadingIndex(store).write(result)
        return result

    @staticmethod
    def result(
        facts: dict[str, dict],
        reading: ProductionReading,
        environment: Environment,
        read_at: str,
        diff: FactsDiff | None,
        started: float,
    ) -> ReadingResult:
        area_facts = AreaFacts(facts)
        areas, outside = area_facts.build()
        modules = [fact for fact in facts.values() if fact.get("kind") == "module"]
        users = reading.rows("users")
        return ReadingResult(
            read_at=read_at,
            odoo_version=environment.odoo_version,
            commit=environment.commit or "",
            areas=areas,
            outside=outside,
            unavailable=list(reading.unavailable),
            modules_used=sum(1 for module in modules if module.get("application")),
            modules_total=len(modules),
            users={key: int(value or 0) for key, value in (users[0] if users else {}).items()},
            changes=FactsDiff.counts(diff),
            models=area_facts.models(),
            elapsed_seconds=round(time.monotonic() - started, 1),
        )
