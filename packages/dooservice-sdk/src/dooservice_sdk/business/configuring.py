"""The business.configure job: the assistant's key into production's odoo.conf, now or in the window.

The key arrives sealed for this agent and is opened in memory only to be written into the
file. Odoo reads the file when it starts: asked for now, production restarts; asked for
the window, it is marked and the nightly round restarts it before reading.
"""

from __future__ import annotations

from dooservice_protocol import ApplyWhen, ConfigureArgs, ConfigureResult

from ..sealing import Sealing
from .configuration import BusinessConfiguration
from .restarts import PendingRestart
from .service import BusinessService


class BusinessConfiguring:
    def __init__(
        self, service: BusinessService, configuration: BusinessConfiguration, restarts: PendingRestart, sealing: Sealing
    ) -> None:
        self.service = service
        self.configuration = configuration
        self.restarts = restarts
        self.sealing = sealing

    async def run(self, args: ConfigureArgs) -> ConfigureResult:
        environment, project = await self.service.located(args.environment)
        key = self.sealing.open(args.sealed_key) if args.sealed_key else ""
        now = args.apply_when == ApplyWhen.NOW
        written = await self.configuration.write(project, environment, key, args.url, now)
        pending = bool(written["written"]) and not now
        if pending:
            self.restarts.mark(project)
        return ConfigureResult(
            written=bool(written["written"]), restarted=bool(written["restarted"]), restart_pending=pending
        )
