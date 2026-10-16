"""The short page an AI in a development console reads first about the project.

A few thousand tokens: what each area uses, what it stands on, and what was made outside
a module. Counts and configuration names, never a record.
"""

from __future__ import annotations

from dooservice_protocol import ReadingResult

from .store import BusinessStore


class ReadingIndex:
    def __init__(self, store: BusinessStore) -> None:
        self.store = store

    def write(self, reading: ReadingResult) -> None:
        lines = [
            f"# This project's production, read at {reading.read_at}",
            f"Odoo {reading.odoo_version or '?'}, commit {reading.commit or '?'}. "
            f"{reading.modules_used} applications of {reading.modules_total} modules installed.",
        ]
        for area in reading.areas:
            lines += ["", f"## {area.area} ({area.records} records)"]
            lines += [f"- {bullet.count} {bullet.label}" for bullet in area.usage]
            lines += [
                f"- {item.kind}: {item.name}" + (f" ({item.value})" if item.value else "") + f" · {item.origin}"
                for item in area.config
            ]
        if reading.outside:
            lines += ["", "## Made outside a module"]
            lines += [f"- {item.kind}: {item.name} on {item.value} · {item.origin}" for item in reading.outside]
        if reading.unavailable:
            lines += ["", "Not read in this Odoo: " + ", ".join(reading.unavailable)]
        self.store.write_text(self.store.index, "\n".join(lines) + "\n")
