"""The brain of a project at a glance: what was read, when, and what is waiting for review."""

from __future__ import annotations

from collections import Counter

from .processes import BrainProcesses
from .store import BrainStore


class BrainSummary:
    def __init__(self, store: BrainStore) -> None:
        self.store = store

    def build(self) -> dict:
        document = self.store.read(self.store.facts)
        facts: dict[str, dict] = document.get("facts", {})
        changes = self.store.read(self.store.changes)
        processes = BrainProcesses(self.store).all
        return {
            "read_at": document.get("read_at", ""),
            "reason": document.get("reason", ""),
            "commit": document.get("commit", ""),
            "odoo_version": document.get("odoo_version", ""),
            "unavailable": document.get("unavailable", []),
            "users": document.get("users", {}),
            "kinds": dict(Counter(str(fact.get("kind")) for fact in facts.values())),
            "origins": dict(
                Counter(str(fact.get("origin")) for fact in facts.values() if fact.get("kind") == "module")
            ),
            "processes": dict(Counter(str(process.get("state")) for process in processes)),
            "changes": {part: len(changes.get(part, [])) for part in ("added", "removed", "changed")},
            "changes_since": changes.get("previous_at", ""),
        }
