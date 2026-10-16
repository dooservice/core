"""Every production read again once a night, inside the server's maintenance window.

The hour comes from the same schedule the updates follow, so the reading lands when the
server is quiet. A night is remembered once its readings ran, so a restart in the window
does not read everything twice; one project that cannot be read does not stop the rest.
A production marked to restart for its odoo.conf restarts here first.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
import logging
from pathlib import Path
from zoneinfo import ZoneInfo

from dooservice_db_agent import EnvironmentRepository, ProjectRepository
from dooservice_models import EnvironmentMode

from ..platform.schedule import ScheduleFile, UpdateClock
from .constants import NIGHTLY_CHECK_SECONDS, NIGHTLY_MARKER_FILE
from .restarts import PendingRestart
from .service import BusinessService

log = logging.getLogger(__name__)


class BusinessNightly:
    def __init__(self, service: BusinessService, data_dir: Path, restarts: PendingRestart | None = None) -> None:
        self.service = service
        self.schedule = ScheduleFile(data_dir)
        self.marker = data_dir / NIGHTLY_MARKER_FILE
        self.restarts = restarts

    async def run(self) -> None:
        while True:
            try:
                await self.round()
            except Exception:
                log.exception("the nightly reading did not run")
            await asyncio.sleep(NIGHTLY_CHECK_SECONDS)

    def tonight(self, now: datetime | None = None) -> str:
        schedule = self.schedule.read()
        moment = now or datetime.now().astimezone()
        if schedule.timezone:
            moment = moment.astimezone(ZoneInfo(schedule.timezone))
        return moment.date().isoformat()

    def already_read(self, night: str) -> bool:
        try:
            return self.marker.read_text().strip() == night
        except OSError:
            return False

    async def round(self, now: datetime | None = None) -> list[str]:
        night = self.tonight(now)
        if not UpdateClock(self.schedule.read()).in_maintenance(now) or self.already_read(night):
            return []
        read = []
        for environment in await EnvironmentRepository.list_all():
            if environment.mode != EnvironmentMode.PRODUCTION:
                continue
            project = await ProjectRepository.get_by_id(environment.project_id)
            try:
                if self.restarts is not None:
                    await self.restarts.honour(project.name, environment)
                await self.service.refresh(project.name, environment, "nightly")
                read.append(project.name)
            except Exception:
                log.warning("the production of %s could not be read tonight", project.name, exc_info=True)
        self.marker.parent.mkdir(parents=True, exist_ok=True)
        self.marker.write_text(night)
        return read
