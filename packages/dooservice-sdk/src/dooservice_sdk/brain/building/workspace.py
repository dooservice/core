"""The operator workspace of a build: a console's, on the scratch database and with no history."""

from __future__ import annotations

import socket
from typing import TYPE_CHECKING

from dooservice_models import Environment, Project
from dooservice_protocol import ConsoleAiMode

from ...console.sidecar import OperatorWorkspace
from ...environments.odoo_conf import OdooConf
from ..store import BrainStore
from .constants import AUTHOR_EMAIL, AUTHOR_NAME
from .names import BuildNames
from .scratch import ScratchDatabase

if TYPE_CHECKING:
    from ...sdk import DooServiceSDK


class BuildWorkspace:
    def __init__(self, sdk: DooServiceSDK, project: Project, environment: Environment, names: BuildNames) -> None:
        self.sdk = sdk
        self.project = project
        self.environment = environment
        self.names = names

    def of(self, scratch: ScratchDatabase, addons_dir: str) -> OperatorWorkspace:
        environment = self.environment
        root = self.sdk.config.projects_dir / self.project.name / environment.name
        brain = BrainStore(self.sdk.config.projects_dir, self.project.name).root
        return OperatorWorkspace(
            environment_id=str(environment.id),
            environment_name=environment.name,
            project_name=self.project.name,
            stage=environment.mode.value,
            odoo_version=environment.odoo_version,
            server=socket.gethostname(),
            branch=environment.branch or "",
            build_url="",
            database=self.names.database,
            database_user=self.names.role,
            database_password=scratch.password,
            database_host=environment.config.pg_db_host,
            database_port=environment.config.pg_db_port,
            addons_path=OdooConf.read_addons_path(root / "config" / "odoo.conf"),
            addons_dir=addons_dir,
            filestore_volume=self.names.volume,
            environment_container=environment.container(),
            author_name=AUTHOR_NAME,
            author_email=AUTHOR_EMAIL,
            image=self.sdk.pins.operator(environment.odoo_version),
            ai_mode=ConsoleAiMode.CODE,
            brain_dir=str(brain) if brain.is_dir() else None,
        )
