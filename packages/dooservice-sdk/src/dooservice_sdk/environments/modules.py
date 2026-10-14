"""What an environment loads, read from the disk rather than from a list somebody keeps.

One tree: the project's repository, with the submodules it declares. A directory holding
a manifest is a module, and its parent is a path Odoo has to be told about.
"""

from __future__ import annotations

from pathlib import Path

from dooservice_models import ODOO_ADDONS_DIR

MANIFESTS = ("__manifest__.py", "__openerp__.py")


class ModuleScan:
    """The Odoo modules a folder holds."""

    @staticmethod
    def scan(addons_path: Path, container_dir: str = ODOO_ADDONS_DIR) -> list[str]:
        """Walk a checked-out tree and return the paths inside the container that hold modules."""
        if not addons_path.exists():
            return []

        parents: set[str] = set()
        for manifest in MANIFESTS:
            for manifest_file in addons_path.rglob(manifest):
                parent = manifest_file.parent.parent
                if parent == addons_path:
                    parents.add(container_dir)
                else:
                    parents.add(f"{container_dir}/{parent.relative_to(addons_path)}")
        return sorted(parents)

    @staticmethod
    def scan_environment(env_dir: Path) -> list[str]:
        """Everything this environment loads: its repository and the submodules it declares."""
        return ModuleScan.scan(env_dir / "addons", ODOO_ADDONS_DIR)
