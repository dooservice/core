"""What a built module adds that would run on its own, stopped on the environment's database.

The environment is a neutralized copy, so nothing it runs should reach anybody; a module
installed after that copy was made brings its scheduled tasks and automated actions back
active. Only the module's own records are touched, found by its XML ids; no business data.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from dooservice_models import POSTGRES_CONTAINER_NAME, POSTGRES_SUPERUSER

from .constants import RUNNING_ON_THEIR_OWN
from .names import BuildNames
from .reading import EnvironmentReading
from .session import StepResult

if TYPE_CHECKING:
    from dooservice_docker import DockerClient


class ModuleQuiet:
    def __init__(self, docker: DockerClient, database: str, reading: EnvironmentReading) -> None:
        self.docker = docker
        self.database = database
        self.reading = reading

    async def stop(self, module: str) -> StepResult:
        if module != BuildNames.clean(module):
            return StepResult(False, f"{module} is not a module name")
        done = []
        for model, table in RUNNING_ON_THEIR_OWN.items():
            if not await self.reading.values(f"SELECT 1 FROM pg_class WHERE relname = '{table}'"):
                continue
            ids = f"SELECT res_id FROM ir_model_data WHERE module = '{module}' AND model = '{model}'"
            sql = f"UPDATE {table} SET active = false WHERE id IN ({ids})"
            command = ["psql", "--no-psqlrc", "-qtA", "-v", "ON_ERROR_STOP=1", "-U", POSTGRES_SUPERUSER]
            result = await self.docker.run_command(POSTGRES_CONTAINER_NAME, [*command, "-d", self.database, "-c", sql])
            if result.exit_code != 0:
                return StepResult(False, result.output)
            done.append(table)
        return StepResult(True, ", ".join(done))
