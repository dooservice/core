"""What a build runs inside its container: Odoo on the scratch database, and the AI.

Odoo prints how its tests went and may still exit 0 after a failure, so a test run
passes only when it exits 0 and says nothing failed.
"""

from __future__ import annotations

import json

from .constants import AI_TIMEOUT_SECONDS, BUILD_COMMAND, ODOO_BIN, ODOO_TIMEOUT_SECONDS
from .session import BuildSession, StepResult


class OdooSteps:
    def __init__(self, session: BuildSession) -> None:
        self.session = session

    async def prepare(self, modules: list[str]) -> StepResult:
        """The scratch database with the environment's modules installed and no demo data."""
        wanted = ",".join(["base", *[name for name in modules if name != "base"]])
        return await self.session.run(
            [ODOO_BIN, "-i", wanted, "--without-demo=all", "--stop-after-init"], ODOO_TIMEOUT_SECONDS
        )

    async def install(self, module: str) -> StepResult:
        return await self.session.run([ODOO_BIN, "-i", module, "--stop-after-init"], ODOO_TIMEOUT_SECONDS)

    async def test(self, module: str) -> StepResult:
        done = await self.session.run(
            [ODOO_BIN, "-u", module, "--test-enable", "--stop-after-init"], ODOO_TIMEOUT_SECONDS
        )
        failed = any(" failed, " in line and " 0 failed, 0 error(s)" not in line for line in done.output.splitlines())
        return StepResult(done.passed and not failed, done.output)

    async def write(self, environment: dict[str, str]) -> tuple[StepResult, dict]:
        """The AI's session; what it reports is the last line of its output, as JSON."""
        done = await self.session.run([BUILD_COMMAND], AI_TIMEOUT_SECONDS, environment)
        lines = [line for line in done.output.strip().splitlines() if line.strip()]
        try:
            report = json.loads(lines[-1]) if lines else {}
        except ValueError:
            report = {}
        return done, report if isinstance(report, dict) else {}
