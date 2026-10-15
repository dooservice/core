"""What changed between two readings of the facts.

Row counts move every day and say nothing about how the business works, so they are left
out of the comparison: a fact changes when what it is changes, not when it grows.
"""

from __future__ import annotations

from .constants import EXPORT_MODULE, HAND_MADE_KINDS, UNCOMPARED_ATTRIBUTES


class FactsDiff:
    def __init__(self, before: dict[str, dict], after: dict[str, dict]) -> None:
        self.before = before
        self.after = after

    @staticmethod
    def stable(fact: dict) -> dict:
        return {key: value for key, value in fact.items() if key not in UNCOMPARED_ATTRIBUTES}

    @property
    def added(self) -> list[str]:
        return sorted(set(self.after) - set(self.before))

    @property
    def removed(self) -> list[str]:
        return sorted(set(self.before) - set(self.after))

    @property
    def changed(self) -> list[str]:
        both = set(self.before) & set(self.after)
        return sorted(key for key in both if self.stable(self.before[key]) != self.stable(self.after[key]))

    @property
    def touched(self) -> set[str]:
        return set(self.removed) | set(self.changed)

    def hand_made(self) -> list[str]:
        """Facts added since the last reading that no module brought: made in Odoo's screens,
        which leaves no XML id or an `__export__` one. One a module brings — the customer's,
        Odoo's or the platform's own, as the assistant's crons — was installed, not made."""
        found = []
        for key in self.added:
            fact = self.after[key]
            if fact.get("kind") not in HAND_MADE_KINDS:
                continue
            modules = set(fact.get("modules") or []) - {EXPORT_MODULE}
            if fact.get("manual") or not modules:
                found.append(key)
        return found

    def document(self, read_at: str, previous_at: str) -> dict:
        labels = {
            key: self.after.get(key, self.before.get(key, {})).get("name", "")
            for key in self.added + self.removed + self.changed
        }
        return {
            "read_at": read_at,
            "previous_at": previous_at,
            "added": self.added,
            "removed": self.removed,
            "changed": self.changed,
            "labels": labels,
        }
