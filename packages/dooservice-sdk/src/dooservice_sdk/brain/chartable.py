"""The models an answer may chart: those of this Odoo with rows, by how many, a few dozen at most."""

from __future__ import annotations

from .constants import CHARTABLE_MODELS_MAX
from .store import BrainStore


class ChartableModels:
    @staticmethod
    def of(store: BrainStore) -> list[str]:
        facts = store.read(store.facts).get("facts", {})
        models = [
            (fact.get("rows") or 0, key.partition(":")[2]) for key, fact in facts.items() if key.startswith("model:")
        ]
        return [name for rows, name in sorted(models, reverse=True) if rows][:CHARTABLE_MODELS_MAX]
