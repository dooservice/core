"""The facts of a project: one flat map from a stable id to what is true about it.

`module:sale`, `field:sale.order.channel`, `cron:12`: an id names one thing and stays the
same from one reading to the next, so two readings compare key by key and a process can
point at the facts it stands on. Every value is picked by name from what was read; a
column nobody listed here does not reach the reading.
"""

from __future__ import annotations

from .configuration_facts import ConfigurationFacts
from .names import OdooName
from .origin import DiskModule
from .production import ProductionReading
from .usage_facts import UsageFacts


class FactsBuilder:
    def __init__(self, reading: ProductionReading, disk: dict[str, DiskModule], code: dict[str, dict]) -> None:
        self.reading = reading
        self.disk = disk
        self.code = code
        self.facts: dict[str, dict] = {}

    def add(self, fact_id: str, kind: str, name: str, **attributes: object) -> None:
        self.facts[fact_id] = {"kind": kind, "name": name, **attributes}

    def build(self) -> dict[str, dict]:
        for row in self.reading.rows("modules"):
            self.module(row)
        for row in self.reading.rows("models"):
            if int(row.get("rows") or 0) > 0 or row.get("state") == "manual":
                name = OdooName.text(row.get("name"))
                self.add(
                    f"model:{row['model']}",
                    "model",
                    name,
                    rows=int(row.get("rows") or 0),
                    custom=row.get("state") == "manual",
                )
        for row in self.reading.rows("fields"):
            self.add(
                f"field:{row['model']}.{row['name']}",
                "field",
                OdooName.text(row.get("label")),
                model=row["model"],
                type=row.get("type", ""),
                relation=row.get("relation") or "",
                manual=row.get("state") == "manual",
                modules=sorted(row.get("modules") or []),
            )
        ConfigurationFacts(self).add_all()
        UsageFacts(self).add_all()
        for name, summary in self.code.items():
            self.add(f"code:{name}", "code", name, **summary)
        return self.facts

    def module(self, row: dict) -> None:
        name = row["name"]
        found = self.disk.get(name)
        self.add(
            f"module:{name}",
            "module",
            OdooName.text(row.get("title")) or name,
            origin=found.origin if found else "odoo",
            version=row.get("version") or "",
            application=bool(row.get("application")),
            path=found.path if found else "",
            submodule=found.submodule if found else "",
            repository=found.repository if found else "",
        )
