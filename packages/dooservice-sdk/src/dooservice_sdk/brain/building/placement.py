"""Where in the working copy a new module goes: beside the project's own, so Odoo finds it.

The first folder the environment already loads modules from; the repository's root when
it holds none yet. Decided before the AI writes, so its own folder does not move it.
"""

from __future__ import annotations

from pathlib import Path

from dooservice_models import ODOO_ADDONS_DIR

from ...environments.modules import ModuleScan


class ModulePlacement:
    def __init__(self, env_root: Path, module: str) -> None:
        found = ModuleScan.scan_environment(env_root)
        self.container_dir = found[0] if found else ODOO_ADDONS_DIR
        relative = self.container_dir.removeprefix(ODOO_ADDONS_DIR).strip("/")
        base = env_root / "addons"
        self.host_dir = (base / relative if relative else base) / module
