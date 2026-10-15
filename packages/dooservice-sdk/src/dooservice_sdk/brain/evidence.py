"""Whether a drafted process stands on something this company does, not only on what is installed.

A process must cite at least one model that holds records, itself or through one of its
fields, automations, scheduled tasks or settings. One that cites only modules, or models
nobody fills, describes Odoo rather than the company, and is dropped.
"""

from __future__ import annotations


class ProcessEvidence:
    def __init__(self, facts: dict[str, dict]) -> None:
        self.facts = facts
        self.used = {
            fact_id.removeprefix("model:")
            for fact_id, fact in facts.items()
            if fact.get("kind") == "model" and int(fact.get("rows") or 0) > 0
        }

    def model_of(self, fact_id: str) -> str:
        fact = self.facts.get(fact_id, {})
        if fact.get("kind") == "model":
            return fact_id.removeprefix("model:")
        return str(fact.get("model") or "")

    def stands(self, process: dict) -> bool:
        cited = {fact for step in process.get("steps", []) for fact in step.get("facts", [])}
        return any(self.model_of(fact) in self.used for fact in cited)
