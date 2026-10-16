"""Where each piece of configuration came from: a module, Studio, or somebody's hands.

A row one of the installed modules brought has an XML id under that module. Studio writes
its customizations under a module of its own. A row with no XML id, or only an exported
one, was made in Odoo's screens.
"""

from __future__ import annotations

from dooservice_protocol import ConfigOrigin

from .constants import EXPORT_MODULE, HAND_MADE_KINDS, STUDIO_MODULE


class FactOrigin:
    @staticmethod
    def of(fact: dict) -> str:
        modules = set(fact.get("modules") or []) - {EXPORT_MODULE}
        if STUDIO_MODULE in modules:
            return ConfigOrigin.STUDIO
        if fact.get("manual") or not modules:
            return ConfigOrigin.MANUAL
        return ConfigOrigin.MODULE

    @classmethod
    def outside_a_module(cls, facts: dict[str, dict]) -> list[tuple[str, dict]]:
        """The facts made in Odoo's screens or with Studio, by id, the kinds a person creates only."""
        return [
            (fact_id, fact)
            for fact_id, fact in sorted(facts.items())
            if fact.get("kind") in HAND_MADE_KINDS and cls.of(fact) != ConfigOrigin.MODULE
        ]
