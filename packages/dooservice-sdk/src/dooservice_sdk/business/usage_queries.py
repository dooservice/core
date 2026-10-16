"""How a company uses its Odoo, asked as counts: never a record, only how many there are of each kind.

A business table is read by one column only, a state, a type or a reference to
configuration, and only to count its rows by it. The name shown for a reference is the
configuration's own, a journal or a plan; a column that holds a person, an amount or a
date is never grouped by. A table or a column this Odoo does not have leaves its section
unavailable and the rest is still read.
"""

from __future__ import annotations

from .constants import SETTING_TABLES, USAGE_DIMENSIONS


class UsageQueries:
    @staticmethod
    def section_name(model: str, column: str) -> str:
        return f"usage:{model}:{column}"

    @staticmethod
    def dimension(table: str, column: str, joined: str, condition: str, model: str) -> tuple[str, ...]:
        value = "to_jsonb(j.name)" if joined else f"to_jsonb(t.{column})"
        join = f" LEFT JOIN {joined} j ON j.id = t.{column}" if joined else ""
        where = f" WHERE {condition}" if condition else ""
        return (
            f"SELECT '{model}' AS model, '{column}' AS dimension, {value} AS value, count(*) AS rows "
            f"FROM {table} t{join}{where} GROUP BY 3",
        )

    @classmethod
    def dimensions(cls) -> list[tuple[str, tuple[str, ...]]]:
        return [
            (cls.section_name(model, column), cls.dimension(table, column, joined, condition, model))
            for model, table, column, joined, condition in USAGE_DIMENSIONS
        ]

    @staticmethod
    def settings() -> list[tuple[str, tuple[str, ...]]]:
        """Each configuration table whole, with the modules that brought each row: a row no
        module brought was made in Odoo's screens, Studio's under its own module."""
        found = []
        for model, table, columns, _kind, _area, has_active in SETTING_TABLES:
            extra = "".join(f", t.{column}" for column in columns)
            where = " WHERE t.active" if has_active else ""
            found.append(
                (
                    f"setting:{model}",
                    (
                        f"SELECT '{model}' AS model, t.id, to_jsonb(t.name) AS name{extra}, "
                        f"array_remove(array_agg(DISTINCT d.module), NULL) AS modules FROM {table} t "
                        f"LEFT JOIN ir_model_data d ON d.model = '{model}' AND d.res_id = t.id{where} GROUP BY t.id",
                    ),
                )
            )
        return found
