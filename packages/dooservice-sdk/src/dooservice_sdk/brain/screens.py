"""The name a screen goes by in this Odoo, read from its facts; the model's own name otherwise."""

from __future__ import annotations

from .store import BrainStore


class ScreenName:
    def __init__(self, store: BrainStore) -> None:
        self.facts: dict[str, dict] = store.read(store.facts).get("facts", {})

    def of(self, model: str) -> str:
        if not model:
            return ""
        fact = self.facts.get(f"model:{model}", {})
        return str(fact.get("name") or model)
