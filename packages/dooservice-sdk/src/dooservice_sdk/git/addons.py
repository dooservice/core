"""What an environment loads, read from the disk rather than from a list somebody keeps.

Two trees, mounted apart: the customer's repository and what the platform checked out
beside it. Both are walked the same way — a directory holding a manifest is a module, and
its parent is a path Odoo has to be told about.
"""

from __future__ import annotations

from pathlib import Path

from dooservice_models import ODOO_ADDONS_DIR, ODOO_EXTRA_ADDONS_DIR

MANIFESTS = ("__manifest__.py", "__openerp__.py")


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


def scan_both(env_dir: Path) -> list[str]:
    """Everything this environment loads: their repository first, then what we added.

    Order is what Odoo resolves a module name with, and theirs winning is the right
    default: an addon the platform added should never quietly replace their own.
    """
    return scan(env_dir / "addons", ODOO_ADDONS_DIR) + scan(
        env_dir / "extra-addons", ODOO_EXTRA_ADDONS_DIR
    )


def is_module(path: Path) -> bool:
    return any((path / m).exists() for m in MANIFESTS)


def module_names(root: Path) -> list[str]:
    """The names of the modules under a directory, by their manifests.

    What makes a directory a module to Odoo is its manifest, so it is what makes one here:
    a folder called `sale_extra` without one is not a module, and listing it would tell
    somebody something false about what that repository offers.
    """
    if not root.is_dir():
        return []
    return sorted({
        manifest.parent.name
        for name in MANIFESTS
        for manifest in root.rglob(name)
        if not any(part.startswith(".") for part in manifest.relative_to(root).parts)
    })
