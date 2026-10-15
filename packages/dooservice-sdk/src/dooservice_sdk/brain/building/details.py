"""Everything a build needs to adopt what was made by hand, read from the environment's database.

The build session has no brain tools, so each adopted thing travels in the AI's
instructions: a field's definition and its options, a record's own row and the server
action it runs. Code and text written by hand never travel: each is a marker, and the
original is kept here to be put back when the AI is done. Definitions only; a business
record is never read.
"""

from __future__ import annotations

import json

from dooservice_protocol import FactKind

from .constants import ADOPTED_TABLES, CODE_MARKER_PREFIX, DEFINITION_SKIPPED, LINKED_ACTION_COLUMNS, MASKED_COLUMNS
from .names import BuildNames
from .reading import EnvironmentReading


class AdoptedCode:
    """One piece of code or hand-written text the AI does not see, and the fact it belongs to."""

    def __init__(self, fact_id: str, value: str) -> None:
        self.fact_id = fact_id
        self.value = value


class AdoptedDetails:
    def __init__(self, reading: EnvironmentReading) -> None:
        self.reading = reading
        self.originals: dict[str, AdoptedCode] = {}

    async def row(self, sql: str, table: str, fact_id: str) -> dict:
        found = await self.reading.values(sql)
        try:
            row = json.loads(found[0]) if found else {}
        except ValueError:
            return {}
        if not isinstance(row, dict):
            return {}
        kept = {key: value for key, value in row.items() if key not in DEFINITION_SKIPPED}
        for column in MASKED_COLUMNS & set(kept):
            if isinstance(kept[column], str) and kept[column].strip():
                marker = f"{CODE_MARKER_PREFIX}{table}_{kept.get('id')}_{column}".upper()
                self.originals[marker] = AdoptedCode(fact_id, kept[column])
                kept[column] = marker
        return kept

    async def field(self, fact_id: str, rest: str) -> dict:
        model, _, name = rest.rpartition(".")
        if model.replace(".", "_") != BuildNames.clean(model.replace(".", "_")) or name != BuildNames.clean(name):
            return {}
        where = f"model = '{model}' AND name = '{name}'"
        definition = await self.row(
            f"SELECT to_jsonb(f) FROM ir_model_fields f WHERE {where}", "ir_model_fields", fact_id
        )
        if definition.get("id") and await self.reading.values(
            "SELECT 1 FROM pg_class WHERE relname = 'ir_model_fields_selection'"
        ):
            definition["selection_options"] = await self.reading.values(
                "SELECT value || ' = ' || name::text FROM ir_model_fields_selection "
                f"WHERE field_id = {int(definition['id'])} ORDER BY sequence"
            )
        return definition

    async def record(self, fact_id: str, kind: str, rest: str) -> dict:
        table = ADOPTED_TABLES.get(FactKind(kind))
        if table is None or not rest.isdigit():
            return {}
        definition = await self.row(f"SELECT to_jsonb(r) FROM {table} r WHERE id = {rest}", table, fact_id)
        for column in LINKED_ACTION_COLUMNS:
            linked = definition.get(column)
            if isinstance(linked, int):
                sql = f"SELECT to_jsonb(s) FROM ir_act_server s WHERE id = {linked}"
                definition[f"{column}_definition"] = await self.row(sql, "ir_act_server", fact_id)
        return definition

    async def complete(self, adopted: dict[str, dict]) -> dict[str, dict]:
        completed = {}
        for fact_id, fact in adopted.items():
            kind, _, rest = fact_id.partition(":")
            if kind == FactKind.FIELD:
                definition = await self.field(fact_id, rest)
            else:
                definition = await self.record(fact_id, kind, rest)
            completed[fact_id] = {**fact, "definition": definition}
        return completed
