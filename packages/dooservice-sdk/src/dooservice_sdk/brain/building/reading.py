"""What the platform reads of the environment's own database for a build: names and counts.

The modules installed there, so the scratch database has the same; and how many records
the models of the new screens hold, the only thing of its data that leaves it. Asked as
the superuser in a session that cannot write.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from dooservice_models import POSTGRES_CONTAINER_NAME, POSTGRES_SUPERUSER

from ..constants import READ_ONLY_SESSION
from .constants import EXPORT_MODULE
from .names import BuildNames

if TYPE_CHECKING:
    from dooservice_docker import DockerClient


class EnvironmentReading:
    def __init__(self, docker: DockerClient, database: str) -> None:
        self.docker = docker
        self.database = database

    async def values(self, sql: str) -> list[str]:
        command = ["psql", "--no-psqlrc", "-qtA", "-v", "ON_ERROR_STOP=1", "-U", POSTGRES_SUPERUSER]
        command += ["-d", self.database, "-c", READ_ONLY_SESSION, "-c", sql]
        result = await self.docker.run_command(POSTGRES_CONTAINER_NAME, command)
        if result.exit_code != 0:
            return []
        return [line.strip() for line in result.output.splitlines() if line.strip()]

    async def installed_modules(self) -> list[str]:
        names = await self.values("SELECT name FROM ir_module_module WHERE state = 'installed' ORDER BY name")
        return [name for name in names if name == BuildNames.clean(name)]

    async def active_mail_servers(self) -> int:
        """Outgoing mail servers left active; a neutralized copy has none."""
        found = await self.values("SELECT count(*) FROM ir_mail_server WHERE active")
        return int(found[0]) if found and found[0].isdigit() else -1

    async def owned(self, model: str, ids: list[int]) -> set[int]:
        """Which of these records a module brought: they have an XML id that is not an export's."""
        table = model.replace(".", "_")
        if not ids or table != BuildNames.clean(table):
            return set()
        listed = ",".join(str(number) for number in ids)
        sql = (
            f"SELECT DISTINCT res_id FROM ir_model_data WHERE model = '{model}' "
            f"AND res_id IN ({listed}) AND module <> '{EXPORT_MODULE}'"
        )
        return {int(value) for value in await self.values(sql) if value.isdigit()}

    async def counts(self, models: list[str]) -> dict[str, int]:
        counted = {}
        for model in models:
            table = model.replace(".", "_")
            if table != BuildNames.clean(table):
                continue
            found = await self.values(f"SELECT count(*) FROM {table}")
            if found and found[0].isdigit():
                counted[model] = int(found[0])
        return counted
