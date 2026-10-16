"""The reading catching up after production's code changed.

A deploy has already succeeded by the time this runs, and nothing here may undo that: a
production that could not be read is logged and left for the night, never a failed deploy.
"""

from __future__ import annotations

import logging

from dooservice_models import Environment, EnvironmentMode

from .service import BusinessService

log = logging.getLogger(__name__)


class DeployedCode:
    def __init__(self, service: BusinessService) -> None:
        self.service = service

    async def catch_up(self, project_name: str, environment: Environment) -> None:
        if environment.mode != EnvironmentMode.PRODUCTION:
            return
        try:
            await self.service.refresh(project_name, environment, "deploy")
        except Exception:
            log.warning("the production of %s could not be read after the deploy", project_name, exc_info=True)
