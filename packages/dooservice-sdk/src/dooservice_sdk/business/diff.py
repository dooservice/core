"""What changed between two readings of the facts.

Row counts move every day and say nothing about how the business works, so they are left
out of the comparison: a fact changes when what it is changes, not when it grows.
"""

from __future__ import annotations

from .constants import UNCOMPARED_ATTRIBUTES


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

    @staticmethod
    def counts(diff: FactsDiff | None) -> dict[str, int]:
        """How many facts were added, removed and changed; nothing on a first reading."""
        if diff is None:
            return {}
        return {"added": len(diff.added), "removed": len(diff.removed), "changed": len(diff.changed)}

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
