"""The flat facts folded into what the panel shows: per area, what is used and what it stands on.

Usage is the counted models and how many distinct journals, teams or stages their records
point at; configuration is each setting with its origin and how many records point at it.
Nothing new is read here: it is the facts, grouped.
"""

from __future__ import annotations

from dooservice_protocol import Area, AreaReading, ConfigFact, UsageBullet

from .constants import AREA_MODELS, DIMENSION_LABELS, SETTING_TABLES, USAGE_DIMENSIONS
from .origins import FactOrigin
from .outside import OutsideModules


class AreaFacts:
    def __init__(self, facts: dict[str, dict]) -> None:
        self.facts = facts
        self.areas: dict[str, AreaReading] = {}
        self.pointing: dict[tuple[str, str], int] = {}
        self.settings = {model: (table, columns, kind, area) for model, table, columns, kind, area, _ in SETTING_TABLES}

    def area(self, name: str) -> AreaReading:
        return self.areas.setdefault(name, AreaReading(area=name))

    def models(self) -> dict[str, int]:
        """Every counted model and how many records it holds; counts only."""
        return {
            fact_id.removeprefix("model:"): int(fact.get("rows") or 0)
            for fact_id, fact in sorted(self.facts.items())
            if fact.get("kind") == "model" and int(fact.get("rows") or 0) > 0
        }

    def count_pointing(self) -> None:
        joined = {(model, column): table for model, _, column, table, _ in USAGE_DIMENSIONS if table}
        for fact_id, fact in self.facts.items():
            if fact.get("kind") != "model":
                continue
            model = fact_id.removeprefix("model:")
            for dimension, values in fact.get("usage", {}).items():
                table = joined.get((model, dimension))
                for name, count in values.items():
                    if table:
                        key = (table, str(name))
                        self.pointing[key] = self.pointing.get(key, 0) + int(count)

    def usage(self) -> None:
        for model, rows in self.models().items():
            fact = self.facts[f"model:{model}"]
            reading = self.area(AREA_MODELS.get(model, Area.OTHER))
            reading.records += rows
            reading.usage.append(UsageBullet(label=str(fact.get("name") or model), count=rows))
            for dimension, values in fact.get("usage", {}).items():
                if dimension in DIMENSION_LABELS:
                    reading.usage.append(UsageBullet(label=DIMENSION_LABELS[dimension], count=len(values)))

    def setting(self, fact: dict) -> ConfigFact | None:
        found = self.settings.get(str(fact.get("model")))
        if found is None:
            return None
        table, columns, kind, _area = found
        if not OutsideModules.shown(fact):
            return None
        value = " · ".join(str(fact[column]) for column in columns if fact.get(column) is not None)
        name = str(fact.get("name") or "")
        return ConfigFact(
            kind=kind, name=name, value=value, origin=FactOrigin.of(fact), count=self.pointing.get((table, name), 0)
        )

    def configuration(self) -> None:
        for fact in self.facts.values():
            if fact.get("kind") != "setting":
                continue
            item = self.setting(fact)
            if item is not None:
                self.area(self.settings[str(fact["model"])][3]).config.append(item)

    def build(self) -> tuple[list[AreaReading], list[ConfigFact]]:
        self.count_pointing()
        self.usage()
        self.configuration()
        areas = sorted(self.areas.values(), key=lambda reading: (-reading.records, reading.area))
        return [area for area in areas if area.usage or area.config], OutsideModules(self.facts, self.settings).build()
