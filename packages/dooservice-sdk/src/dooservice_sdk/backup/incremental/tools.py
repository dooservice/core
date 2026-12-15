"""The programs a backup runs inside an Odoo container, and what that container mounts.

They live in this package as plain files and are copied into the backups folder each
time, where the container sees them. Nothing has to be built into the Odoo images.
"""

from __future__ import annotations

from importlib import resources
from pathlib import Path

from dooservice_models import DOOSERVICE_NETWORK_NAME, ODOO_BACKUPS_DIR, ODOO_DATA_DIR, Environment

from ...environments.odoo import OdooContainer
from .constants import (
    FILESTORE_ROOT,
    FILESTORE_SCRIPT,
    REPLACED_PREFIX,
    RESTORING_PREFIX,
    SCRIPTS_PACKAGE,
    SOURCE_DATA_DIR,
    TOOLS_MOUNT,
    TRANSFER_SCRIPT,
)


class ContainerTools:
    def __init__(self, host_dir: Path) -> None:
        self.host_dir = host_dir

    def install(self) -> None:
        target = self.host_dir / Path(TOOLS_MOUNT).name
        target.mkdir(parents=True, exist_ok=True)
        for name in (FILESTORE_SCRIPT, TRANSFER_SCRIPT):
            (target / name).write_bytes(resources.files(SCRIPTS_PACKAGE).joinpath(name).read_bytes())

    @staticmethod
    def inside(path: Path) -> str:
        """Where a file of the backups folder is, seen from the container."""
        return f"{ODOO_BACKUPS_DIR}/{path.name}"

    @staticmethod
    def filestore(*args: str) -> list[str]:
        return ["python3", f"{TOOLS_MOUNT}/{FILESTORE_SCRIPT}", *args]

    @staticmethod
    def transfer(*args: str) -> list[str]:
        return ["python3", f"{TOOLS_MOUNT}/{TRANSFER_SCRIPT}", *args]

    @staticmethod
    def filestore_of(environment: Environment) -> str:
        return f"{FILESTORE_ROOT}/{environment.config.pg_db_name}"

    @staticmethod
    def staged_filestore_of(environment: Environment) -> str:
        return f"{FILESTORE_ROOT}/{RESTORING_PREFIX}{environment.id.hex}"

    @staticmethod
    def replaced_filestore_of(environment: Environment) -> str:
        return f"{FILESTORE_ROOT}/{REPLACED_PREFIX}{environment.id.hex}"

    @staticmethod
    def source_filestore_of(environment: Environment) -> str:
        return f"{SOURCE_DATA_DIR}/filestore/{environment.config.pg_db_name}"

    def mounts(self, environment: Environment, source: Environment | None = None) -> dict[str, str]:
        volumes = {OdooContainer.data_volume(environment): ODOO_DATA_DIR, str(self.host_dir): ODOO_BACKUPS_DIR}
        if source is not None:
            volumes[OdooContainer.data_volume(source)] = SOURCE_DATA_DIR
        return volumes

    @staticmethod
    def network() -> str:
        return DOOSERVICE_NETWORK_NAME
