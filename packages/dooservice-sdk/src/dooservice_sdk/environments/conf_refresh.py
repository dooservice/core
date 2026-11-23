"""Every environment's `odoo.conf` brought to what this agent writes, when it starts.

An environment's configuration is only written when something deploys it, so a change in
what is written reaches each one at its next deploy — weeks later, for one nobody touches.
Here each is rendered as this version would write it and, when that differs from the file
on disk, written again; its pooler's pool is sized again with it.

Odoo reads the file when it starts. A development environment is restarted at once: it
cuts nobody's service, and it is where a stale configuration hurts. A production one keeps
running and takes the new file at its next deploy or image renewal, never by surprise.
"""

from __future__ import annotations

import logging
from pathlib import Path

from dooservice_db_agent import EnvironmentRepository, ProjectRepository
from dooservice_models import Environment, EnvironmentMode, LifecycleState
from dooservice_sdk.environments.modules import ModuleScan
from dooservice_sdk.environments.odoo_conf import OdooConf

from .conf_file import ConfFile
from .service import EnvironmentService

log = logging.getLogger(__name__)


class ConfRefresh:
    def __init__(self, environments: EnvironmentService, pool_size: int) -> None:
        self.environments = environments
        self.pool_size = pool_size

    async def run(self) -> list[str]:
        """The environments whose configuration was written again."""
        if self.environments.projects_dir is None:
            return []
        refreshed = []
        for environment in await EnvironmentRepository.list_all():
            if environment.lifecycle_state != LifecycleState.ACTIVE:
                continue
            try:
                if await self.refresh(environment):
                    refreshed.append(environment.name)
            except Exception:
                log.warning("Could not bring the odoo.conf of %s up to date", environment.name, exc_info=True)
        log.info("odoo.conf written again for %d environment(s)", len(refreshed))
        return refreshed

    async def refresh(self, environment: Environment) -> bool:
        projects_dir = self.environments.projects_dir
        if projects_dir is None:
            return False
        project = await ProjectRepository.get_by_id(environment.project_id)
        root = projects_dir / project.name / environment.name
        path = root / "config" / "odoo.conf"
        if not path.is_symlink() and not path.exists():
            return False
        await self.pool(environment)
        wanted = OdooConf.render(environment, ModuleScan.scan_environment(root), self.pool_size, OdooConf.kept(path))
        if self.unchanged(path, wanted):
            return False
        OdooConf.write(path, environment, ModuleScan.scan_environment(root), self.pool_size)
        if environment.mode == EnvironmentMode.DEVELOPMENT:
            container = await self.environments.live_container(environment)
            if container:
                await self.environments.docker.restart_container(container)
        return True

    async def pool(self, environment: Environment) -> None:
        """Its pooler's pool, sized as this version sizes it: the same count its odoo.conf adds up to."""
        config = environment.config
        if config.pg_db_name and config.pg_db_user:
            await self.environments.pgdog.update_pool_size(
                config.pg_db_name, config.pg_db_user, config.base_workers + config.extra_workers
            )

    @staticmethod
    def unchanged(path: Path, wanted: str) -> bool:
        try:
            return ConfFile.text(path) == wanted
        except OSError:
            return False
