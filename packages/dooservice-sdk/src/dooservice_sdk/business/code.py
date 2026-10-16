"""What a customer's module adds to Odoo, read from its source as Python reads it.

Its manifest, the models it defines and those it extends, the fields it declares and the
methods it overrides; views and reports from its XML. Nothing is run and nothing is
imported: the files are parsed, and one that does not parse is skipped.
"""

from __future__ import annotations

import ast
from pathlib import Path

from .constants import MAX_SOURCE_BYTES
from .syntax import ModelSyntax
from .xml_records import XmlRecords


class ModuleCode:
    def __init__(self, module_dir: Path) -> None:
        self.module_dir = module_dir
        self.defines: set[str] = set()
        self.inherits: set[str] = set()
        self.fields: set[str] = set()
        self.overrides: set[str] = set()

    def manifest(self) -> dict:
        for name in ("__manifest__.py", "__openerp__.py"):
            try:
                value = ast.literal_eval((self.module_dir / name).read_text())
            except (OSError, ValueError, SyntaxError):
                continue
            if isinstance(value, dict):
                return value
        return {}

    def read(self) -> dict:
        for source in sorted(self.module_dir.rglob("*.py")):
            if source.stat().st_size <= MAX_SOURCE_BYTES:
                self.read_source(source)
        manifest = self.manifest()
        records = XmlRecords(self.module_dir).read()
        return {
            "title": str(manifest.get("name", "")),
            "depends": sorted(str(name) for name in manifest.get("depends", []) if isinstance(name, str)),
            "defines": sorted(self.defines),
            "inherits": sorted(self.inherits - self.defines),
            "fields": sorted(self.fields),
            "overrides": sorted(self.overrides),
            **records,
        }

    def read_source(self, source: Path) -> None:
        try:
            tree = ast.parse(source.read_text())
        except (OSError, SyntaxError, ValueError):
            return
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                self.read_class(node)

    def read_class(self, node: ast.ClassDef) -> None:
        declared: dict[str, list[str]] = {}
        field_names: list[tuple[str, str]] = []
        for statement in node.body:
            if not isinstance(statement, ast.Assign) or len(statement.targets) != 1:
                continue
            target = statement.targets[0]
            if not isinstance(target, ast.Name):
                continue
            if target.id in ("_name", "_inherit"):
                declared[target.id] = ModelSyntax.names(statement.value)
            elif kind := ModelSyntax.field_kind(statement.value):
                field_names.append((target.id, kind))
        own = declared.get("_name", [])
        extended = declared.get("_inherit", [])
        model = (own or extended or [""])[0]
        if not model:
            return
        self.defines.update(own)
        self.inherits.update(extended)
        self.fields.update(f"{model}.{name}:{kind}" for name, kind in field_names)
        if extended and not (set(own) - set(extended)):
            self.overrides.update(
                f"{model}.{item.name}" for item in node.body if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)
            )
