"""The use of a company's Odoo in its facts: how each model's records are spread, and its settings.

A model counted by its use is a fact even when the planner's estimate of its rows was
nothing: the count is exact, the estimate only a guess. The spread is kept under `usage`
and is not compared from one reading to the next, as rows are not.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .constants import COUNTING_DIMENSIONS
from .names import OdooName

if TYPE_CHECKING:
    from .facts import FactsBuilder


class UsageFacts:
    def __init__(self, builder: FactsBuilder) -> None:
        self.builder = builder

    def add_all(self) -> None:
        for name, rows in self.builder.reading.sections.items():
            if name.startswith("usage:"):
                for row in rows:
                    self.spread(row)
            elif name.startswith("setting:"):
                for row in rows:
                    self.setting(row)

    def spread(self, row: dict) -> None:
        model, count = str(row["model"]), int(row.get("rows") or 0)
        if count <= 0:
            return
        fact = self.builder.facts.get(f"model:{model}")
        if fact is None:
            self.builder.add(f"model:{model}", "model", model, rows=0, custom=False)
            fact = self.builder.facts[f"model:{model}"]
        value = OdooName.text(row.get("value")) or "none"
        usage = fact.setdefault("usage", {})
        usage.setdefault(str(row["dimension"]), {})[value] = count
        if str(row["dimension"]) in COUNTING_DIMENSIONS:
            fact["rows"] = max(int(fact.get("rows") or 0), sum(usage[str(row["dimension"])].values()))

    def setting(self, row: dict) -> None:
        skipped = ("model", "id", "name", "modules")
        details = {key: value for key, value in row.items() if key not in skipped and value is not None}
        self.builder.add(
            f"setting:{row['model']}:{row['id']}",
            "setting",
            OdooName.text(row.get("name")),
            model=row["model"],
            modules=sorted(row.get("modules") or []),
            **details,
        )
