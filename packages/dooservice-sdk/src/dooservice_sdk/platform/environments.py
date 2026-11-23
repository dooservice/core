"""Environments taking the Odoo image the platform pins, never by surprise.

Recreating an environment's container cuts off whoever is using it, so it happens only
where a restart was coming anyway — a deploy — or in the server's window, once the image
has waited long enough for a deploy to take it, or sooner when the platform marks it
urgent, or when somebody asks. A production environment is backed up first. One that
does not come up on the new image goes back to the one it had, on the network it had, and
that image is not tried on it again. A container made when Odoo could still write its configuration folder
with more than it needs of root, or on the shared network is due in the next window, whatever its image.
"""

from __future__ import annotations

import logging
import time

from dooservice_db_agent import EnvironmentRepository, ProjectRepository
from dooservice_docker import DockerClient
from dooservice_models import (
    DOOSERVICE_NETWORK_NAME,
    BackupSource,
    BackupType,
    Environment,
    EnvironmentMode,
    LifecycleState,
)
from dooservice_models.constants import ENVIRONMENT_HEALTH_TIMEOUT_SECONDS, ENVIRONMENT_IMAGE_GRACE_DAYS

from ..backup import BackupService
from ..environments import EnvironmentService
from ..environments.constants import ODOO_CONFIG_DIR
from .constants import SECONDS_PER_DAY
from .health import ContainerHealth
from .pins import ImagePins
from .recreate import ContainerRecreation
from .retired_layer import RetiredBusinessLayer

log = logging.getLogger(__name__)


class EnvironmentImages:
    def __init__(
        self, docker: DockerClient, environments: EnvironmentService, backups: BackupService, pins: ImagePins
    ) -> None:
        self.docker = docker
        self.environments = environments
        self.backups = backups
        self.pins = pins
        self.containers = ContainerRecreation(docker, environments)
        self.exposed: set[str] = set()

    async def pending(self) -> list[Environment]:
        """Live environments whose container runs something other than their version's pin."""
        live = [
            environment
            for environment in await EnvironmentRepository.list_all()
            if environment.lifecycle_state == LifecycleState.ACTIVE
        ]
        return [environment for environment in live if await self.is_pending(environment)]

    async def is_pending(self, environment: Environment) -> bool:
        container = await self.environments.live_container(environment)
        wanted = await self.docker.image_id(self.pins.odoo(environment.odoo_version))
        if not container or not wanted:
            return False
        if (
            await self.docker.writes_to(container, ODOO_CONFIG_DIR)
            or not await self.docker.confined(container)
            or not await self.environments.networks.is_on_its_own(environment, container)
        ):
            self.exposed.add(str(environment.id))
            return True
        self.exposed.discard(str(environment.id))
        return await self.docker.running_image(container) != wanted

    async def restart(self, environment: Environment) -> None:
        """What a deploy does at its end: a restart, or the new image when one is waiting —
        without another backup, the deploy took its own."""
        if await self.is_pending(environment) and not self.rejecting(environment):
            await self.renew(environment, backup=False)
        elif environment.container_id:
            await self.docker.restart_container(environment.container_id)

    def rejecting(self, environment: Environment) -> bool:
        return self.pins.rejected(str(environment.id), environment.odoo_version)

    def due(self, environment: Environment, urgent: bool) -> bool:
        """Whether the window may take it now: waited long enough, urgent, or exposed."""
        if self.rejecting(environment):
            return False
        if str(environment.id) in self.exposed:
            return True
        waited = time.time() - self.pins.odoo_since(environment.odoo_version)
        return urgent or waited >= ENVIRONMENT_IMAGE_GRACE_DAYS * SECONDS_PER_DAY

    async def renew(self, environment: Environment, backup: bool = True) -> bool:
        """Onto the pinned image, or back onto the one it had. Whether it took the new one."""
        container = await self.environments.live_container(environment)
        if not container:
            return False
        previous = await self.docker.running_image(container)
        was_running = await self.environments.is_running(container)
        apart = await self.environments.networks.is_on_its_own(environment, container)
        if backup and environment.mode == EnvironmentMode.PRODUCTION:
            project = await ProjectRepository.get_by_id(environment.project_id)
            await self.backups.create(
                environment,
                project.name,
                backup_type=BackupType.FULL,
                description="Before the new Odoo image",
                source=BackupSource.PRE_DEPLOY,
            )
        await self.containers.recreate(environment, container, "", was_running)
        if not was_running:
            return True
        health = ContainerHealth(self.docker)
        if await health.wait(environment.container(), ENVIRONMENT_HEALTH_TIMEOUT_SECONDS):
            log.info("%s now runs %s", environment.name, self.pins.odoo(environment.odoo_version))
            await RetiredBusinessLayer(self.docker, self.environments.pg, self.environments.projects_dir).clear(
                environment
            )
            return True
        log.warning("%s did not come up on its new image; putting back the one it had", environment.name)
        self.pins.reject(str(environment.id), self.pinned_digest(environment))
        back_on = "" if apart else DOOSERVICE_NETWORK_NAME
        await self.containers.recreate(environment, environment.container(), previous, start=True, network=back_on)
        return False

    def pinned_digest(self, environment: Environment) -> str:
        return self.pins.odoo_digest(environment.odoo_version)
