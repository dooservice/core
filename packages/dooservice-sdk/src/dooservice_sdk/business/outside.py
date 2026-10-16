"""What production holds that no module brought: made by hand in its screens, or with Studio.

The panel lists them apart from the areas, because they are what nobody had seen together:
a category somebody made, an automation written by hand, a field added with Studio.
"""

from __future__ import annotations

from dooservice_protocol import ConfigFact, ConfigKind

from .constants import HAND_MADE_CONFIG_KINDS, LOCATION_USAGE_SHOWN
from .origins import FactOrigin


class OutsideModules:
    def __init__(self, facts: dict[str, dict], settings: dict[str, tuple]) -> None:
        self.facts = facts
        self.settings = settings

    def kind_of(self, fact: dict) -> str:
        if fact.get("kind") == "setting":
            found = self.settings.get(str(fact.get("model")))
            return str(found[2]) if found else ConfigKind.COMPANY_SETTING
        return str(HAND_MADE_CONFIG_KINDS.get(str(fact.get("kind")), ConfigKind.COMPANY_SETTING))

    @staticmethod
    def value_of(fact: dict) -> str:
        """The model a hand-made thing hangs on, so `Zone` reads as a field of partners."""
        return "" if fact.get("kind") == "setting" else str(fact.get("model") or "")

    @staticmethod
    def shown(fact: dict) -> bool:
        if fact.get("kind") == "setting" and fact.get("model") == "stock.location":
            return fact.get("usage") == LOCATION_USAGE_SHOWN
        return True

    def build(self) -> list[ConfigFact]:
        return [
            ConfigFact(
                kind=self.kind_of(fact),
                name=str(fact.get("name") or fact_id),
                value=self.value_of(fact),
                origin=FactOrigin.of(fact),
            )
            for fact_id, fact in FactOrigin.outside_a_module(self.facts)
            if self.shown(fact)
        ]
