"""The built module installed on the environment's own database, where the preview shows it.

Its odoo.conf is written again first, so Odoo finds a module folder that is new, then
the module is installed by the environment's own Odoo with nothing served, what it adds
that runs on its own is stopped, and the environment is restarted to load its code.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from dooservice_models import Environment

from ...environments.constants import ODOO_CONFIG_FILE
from ...environments.modules import ModuleScan
from ...environments.odoo_conf import OdooConf
from ...environments.service import EnvironmentService
from .constants import ODOO_TIMEOUT_SECONDS
from .quiet import ModuleQuiet
from .session import StepResult


class EnvironmentInstall:
    def __init__(
        self, environments: EnvironmentService, env_root: Path, pool_size: int, quiet: ModuleQuiet | None = None
    ) -> None:
        self.environments = environments
        self.env_root = env_root
        self.pool_size = pool_size
        self.quiet = quiet
        self.quieted = StepResult(True, "")

    async def run(self, environment: Environment, module: str) -> StepResult:
        conf = self.env_root / "config" / "odoo.conf"
        OdooConf.write(conf, environment, ModuleScan.scan_environment(self.env_root), self.pool_size)
        container = await self.environments.live_container(environment)
        if not container:
            return StepResult(False, "the environment is not running")
        command = ["odoo", "-c", ODOO_CONFIG_FILE, "-i", module, "--stop-after-init", "--no-http"]
        try:
            done = await asyncio.wait_for(
                self.environments.docker.run_command(container, command), ODOO_TIMEOUT_SECONDS
            )
        except TimeoutError:
            return StepResult(False, f"installing {module} did not finish within {ODOO_TIMEOUT_SECONDS} seconds")
        if self.quiet is not None and done.exit_code == 0:
            self.quieted = await self.quiet.stop(module)
        await self.environments.docker.restart_container(container)
        return StepResult(done.exit_code == 0 and not self.loading_failed(done.output, module), done.output)

    @staticmethod
    def loading_failed(output: str, module: str) -> bool:
        """An error Odoo logged while loading modules or this one, which it may survive with exit 0."""
        return any(" ERROR " in line and ("odoo.modules" in line or module in line) for line in output.splitlines())
