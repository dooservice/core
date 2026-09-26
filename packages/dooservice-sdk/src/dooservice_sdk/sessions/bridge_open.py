"""Opening a bridge against an environment, for reading and nothing else.

The bridge runs inside that environment's own image with its `odoo.conf` mounted read
only, so the database credentials are the ones Odoo already uses and no second copy of a
password exists anywhere. Its runtime is written to disk first: the agent ships as a
single binary, and Docker mounting a path that is not there creates it empty and fails
from the inside, saying a file is missing rather than that the mount was wrong.
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from dooservice_db_agent import EnvironmentRepository, ProjectRepository
from dooservice_docker import DockerClient
from dooservice_models import ODOO_IMAGE

from ..bridge import BridgeMode, BridgeSession, BridgeSpec
from ..bridge.materialize import materialize
from ..environments.odoo import ODOO_CONFIG_DIR


async def open_for_reading(docker: DockerClient, projects_dir: Path, environment_id: str) -> BridgeSession:
    """A bridge on that environment, with only the read verbs in the process.

    Read-only is not a rule this asks the bridge to keep: in this mode the write verbs are
    never defined, so no prompt and no mistake can reach them.
    """
    environment = await EnvironmentRepository.get(UUID(environment_id))
    project = await ProjectRepository.get_by_id(environment.project_id)
    root = projects_dir / project.name / environment.name

    spec = BridgeSpec(
        image=f"{ODOO_IMAGE}:{environment.odoo_version}",
        database=environment.config.pg_db_name,
        config_dir=str(root / "config"),
        config_file=f"{ODOO_CONFIG_DIR}/odoo.conf",
        mode=BridgeMode.READ,
        addons_dir=str(root / "addons") if (root / "addons").exists() else "",
        extra_addons_dir=str(root / "extra-addons") if (root / "extra-addons").exists() else "",
        runtime_dir=str(materialize(projects_dir.parent)),
    )
    return await BridgeSession.start(docker, spec)
