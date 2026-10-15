"""What is checked of a built module by reading it: that it is there, and that it adds no `x_` field.

A field whose name starts with `x_` is one made by hand or with Studio; a module that
defines one would collide with them. Read with `ast`, never imported.
"""

from __future__ import annotations

import ast
from pathlib import Path

from ..constants import MAX_SOURCE_BYTES
from .constants import HAND_FIELD_PREFIX
from .view_models import ViewModels


class ModuleChecks:
    def __init__(self, module_dir: Path) -> None:
        self.module_dir = module_dir

    def written(self) -> bool:
        return (self.module_dir / "__manifest__.py").is_file()

    def hand_made_fields(self) -> list[str]:
        found = []
        for source in sorted(self.module_dir.rglob("*.py")):
            if source.stat().st_size > MAX_SOURCE_BYTES:
                continue
            try:
                tree = ast.parse(source.read_text(errors="replace"))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and self.is_field(node.value):
                    found += [
                        t.id for t in node.targets if isinstance(t, ast.Name) and t.id.startswith(HAND_FIELD_PREFIX)
                    ]
        return found

    @staticmethod
    def is_field(value: ast.expr) -> bool:
        call = value if isinstance(value, ast.Call) else None
        func = call.func if call is not None else None
        return isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "fields"

    def view_models(self) -> list[str]:
        """The models the module's views are about, read from its XML."""
        return ViewModels(self.module_dir).read()
