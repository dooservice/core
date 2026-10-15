"""What an adoption is about, read from the brain's facts: the hand-made facts asked for.

Only facts the last reading found are taken, and only those made by hand; any other id
is left out, so the AI is never told to adopt what a module already owns.
"""

from __future__ import annotations

from dooservice_protocol import BrainBuildArgs, BrainRequestKind, FactKind

from ..constants import HAND_MADE_KINDS
from ..store import BrainStore
from .constants import HAND_FIELD_PREFIX, UNOWNED_KINDS
from .details import AdoptedCode, AdoptedDetails
from .reading import EnvironmentReading


class Adoption:
    """What a build adopts, as the AI reads it, and the code it does not read, by marker."""

    def __init__(self, facts: dict[str, dict] | None = None, originals: dict[str, AdoptedCode] | None = None) -> None:
        self.facts = facts or {}
        self.originals = originals or {}


class AdoptedFacts:
    def __init__(self, facts: dict[str, dict]) -> None:
        self.facts = facts

    @classmethod
    async def of_build(cls, args: BrainBuildArgs, store: BrainStore, reading: EnvironmentReading) -> Adoption:
        """What an adoption takes, from the facts of the last reading, each with its definition."""
        if args.kind != BrainRequestKind.ADOPT:
            return Adoption()
        confirmed = await cls(store.read(store.facts).get("facts", {})).confirmed(args.facts, reading)
        details = AdoptedDetails(reading)
        return Adoption(await details.complete(confirmed), details.originals)

    def chosen(self, wanted: list[str]) -> dict[str, dict]:
        return {fact_id: self.facts[fact_id] for fact_id in wanted if self.hand_made(fact_id)}

    def hand_made(self, fact_id: str) -> bool:
        fact = self.facts.get(fact_id)
        if not fact or fact.get("kind") not in HAND_MADE_KINDS:
            return False
        if fact.get("kind") == FactKind.FIELD:
            return bool(fact.get("manual"))
        if not fact_id.partition(":")[2].isdigit():
            return False
        return not fact.get("modules")

    async def confirmed(self, wanted: list[str], reading: EnvironmentReading) -> dict[str, dict]:
        """The chosen facts, less the automations and tasks a module brought after all."""
        chosen = self.chosen(wanted)
        for kind, model in UNOWNED_KINDS.items():
            ids = {int(fact_id.partition(":")[2]): fact_id for fact_id in chosen if fact_id.startswith(f"{kind}:")}
            for owned in await reading.owned(model, [number for number in ids if number]):
                chosen.pop(ids[owned], None)
        return chosen


class AdoptedModels:
    @staticmethod
    def of(adopted: dict[str, dict]) -> list[str]:
        return sorted({str(fact["model"]) for fact in adopted.values() if fact.get("model")})

    @staticmethod
    def field_names(adopted: dict[str, dict]) -> set[str]:
        """The `x_` names an adoption may define: the hand-made fields it adopts, and no other."""
        return {
            fact_id.rpartition(".")[2]
            for fact_id, fact in adopted.items()
            if fact.get("kind") == FactKind.FIELD and fact_id.rpartition(".")[2].startswith(HAND_FIELD_PREFIX)
        }
