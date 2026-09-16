"""Running the steps of a change set in a one-shot Odoo beside an environment.

The container is the environment's own image with its own config, data and addons, so
what it loads is what the running server loads. It is started for one run and removed
after it; nothing of it lives in the environment's container, which keeps serving its
users while this works.

The steps and the script go in through a directory made for the run, and the result
comes back the same way, as a file. Reading Odoo's log for it would mean parsing a
stream full of everything else Odoo has to say.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile

from dooservice_docker import DockerClient
from dooservice_models.constants import DOOSERVICE_NETWORK_NAME, ODOO_IMAGE
from dooservice_models.environment import Environment

from ..environments.odoo import ODOO_CONFIG_FILE
from ..environments.service import EnvironmentService
from ..errors import ChangeSetNotRunError

SCRIPT = Path(__file__).parent / "odoo_steps.py"
WORKDIR = "/changeset"


class ChangeSetExecutor:
    def __init__(self, docker: DockerClient, environments: EnvironmentService) -> None:
        self.docker = docker
        self.environments = environments

    async def run(self, environment: Environment, mode: str, steps: list[dict]) -> dict:
        volumes, _ = await self.environments.odoo_volumes(environment)
        workdir = Path(tempfile.mkdtemp(prefix="changeset-"))
        try:
            workdir.chmod(0o777)
            shutil.copy(SCRIPT, workdir / SCRIPT.name)
            (workdir / "request.json").write_text(json.dumps({"mode": mode, "steps": steps}, ensure_ascii=False))
            result = await self.docker.run_ephemeral(
                image=f"{ODOO_IMAGE}:{environment.odoo_version}",
                command=self.command(environment),
                network=DOOSERVICE_NETWORK_NAME,
                volumes={**volumes, str(workdir): WORKDIR},
            )
            outcome = workdir / "result.json"
            if not outcome.exists():
                raise ChangeSetNotRunError(result.exit_code, result.output)
            return json.loads(outcome.read_text())
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    @staticmethod
    def command(environment: Environment) -> list[str]:
        """`odoo shell` reads its program from standard input when it is not a terminal."""
        return [
            "bash", "-c",
            f"odoo shell -c {ODOO_CONFIG_FILE} -d {environment.config.pg_db_name} --no-http "
            f"< {WORKDIR}/{SCRIPT.name}",
        ]
