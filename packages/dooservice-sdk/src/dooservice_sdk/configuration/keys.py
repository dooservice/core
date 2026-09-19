"""Naming a record so the same one can be found in a database that never saw it.

An id is true in one database and a lie in every other. A natural key is what survives the
trip: a tax number, a code, a name and the company it belongs to. Everything that travels
in a pass is named this way, and anything that cannot be named this way does not travel —
it is handed to a person with the reason written down.
"""

from __future__ import annotations

import msgspec

from .catalog import ConfigCatalog


class KeyOutcome(msgspec.Struct):
    ok: bool
    key: dict = msgspec.field(default_factory=dict)
    reason: str = ""


class ValueOutcome(msgspec.Struct):
    ok: bool
    value: object = None
    reason: str = ""


class KeyMaker:
    """Builds the name of a record from what a snapshot holds.

    Uniqueness is decided against the snapshot itself rather than hoped for: every record
    of the model is already in hand, so a key that would match two of them is rejected
    here, before it can match the wrong one in production.
    """

    def __init__(self, catalog: ConfigCatalog) -> None:
        self.catalog = catalog

    def of(self, model: str, row: dict, rows: list[dict], relations: dict, snapshot) -> KeyOutcome:
        if row.get("xml_id"):
            return KeyOutcome(ok=True, key={"xml_id": row["xml_id"]})
        spec = self.catalog.of(model)
        for candidate in spec.named_by(row):
            if self.counts(candidate, row, rows) != 1:
                continue
            named = self.named(candidate, row, relations, snapshot)
            if named.ok:
                return KeyOutcome(ok=True, key=named.value)
        return KeyOutcome(ok=False, reason=f"no key of {model} names this record on its own")

    def named(self, candidate: tuple[str, ...], row: dict, relations: dict, snapshot) -> ValueOutcome:
        key = {}
        for field in candidate:
            portable = Portable(self.catalog).of(row.get(field), relations.get(field, ""), snapshot)
            if not portable.ok:
                return ValueOutcome(ok=False, reason=portable.reason)
            key[field] = portable.value
        return ValueOutcome(ok=True, value=key)

    @staticmethod
    def counts(candidate: tuple[str, ...], row: dict, rows: list[dict]) -> int:
        wanted = tuple(KeyMaker.flat(row.get(field)) for field in candidate)
        return sum(1 for other in rows if tuple(KeyMaker.flat(other.get(field)) for field in candidate) == wanted)

    @staticmethod
    def flat(value):
        return value[0] if isinstance(value, list) and value and isinstance(value[0], int) else value


class Portable:
    """A value as it can be written somewhere else.

    A number or a string travels as itself. A link to another record travels as that
    record's own name, so `company_id` arrives pointing at the company with the same tax
    number rather than at whatever holds id 1. A link to something the catalogue does not
    capture cannot travel at all, and says so.
    """

    def __init__(self, catalog: ConfigCatalog) -> None:
        self.catalog = catalog

    def of(self, value, relation: str, snapshot) -> ValueOutcome:
        if isinstance(value, list) and value and isinstance(value[0], int):
            return self.referenced(value[0], relation, snapshot)
        if isinstance(value, list):
            return ValueOutcome(ok=False, reason="a list of records is not captured yet")
        return ValueOutcome(ok=True, value=value)

    def referenced(self, record_id: int, relation: str, snapshot) -> ValueOutcome:
        if not relation:
            return ValueOutcome(ok=False, reason="the field points at a record of an unknown model")
        if not self.catalog.knows(relation):
            return ValueOutcome(ok=False, reason=f"it points at {relation}, which is not configuration")
        held = snapshot.models.get(relation)
        row = held.by_id.get(record_id) if held else None
        if row is None:
            return ValueOutcome(ok=False, reason=f"the {relation} it points at was not captured")
        named = KeyMaker(self.catalog).of(relation, row, held.rows, held.relations, snapshot)
        if not named.ok:
            return ValueOutcome(ok=False, reason=named.reason)
        return ValueOutcome(ok=True, value={"lookup": {"model": relation, "key": named.key}})
