"""The two shapes an Odoo model's source is read for: names it declares, and field calls."""

from __future__ import annotations

import ast


class ModelSyntax:
    @staticmethod
    def names(value: ast.expr) -> list[str]:
        """`_name = "a"` or `_inherit = ["a", "b"]`, as the names they hold."""
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            return [value.value]
        if isinstance(value, ast.List | ast.Tuple):
            return [item.value for item in value.elts if isinstance(item, ast.Constant) and isinstance(item.value, str)]
        return []

    @staticmethod
    def field_kind(value: ast.expr) -> str:
        """`Char` for `fields.Char(...)`, nothing for anything else."""
        if not isinstance(value, ast.Call) or not isinstance(value.func, ast.Attribute):
            return ""
        owner = value.func.value
        return value.func.attr if isinstance(owner, ast.Name) and owner.id == "fields" else ""
