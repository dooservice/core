"""What an adoption may not change, taken before and after the module is installed.

For each adopted field, how many rows its model holds and a checksum of the field's
values; for each adopted record, that it is still there and its table holds as many as
before. Only whether they match leaves the database, never a value.
"""

from __future__ import annotations

from dooservice_protocol import FactKind

from .constants import ADOPTED_TABLES, COLUMNLESS_TYPES
from .names import BuildNames
from .reading import EnvironmentReading
from .session import StepResult


class AdoptedFingerprint:
    def __init__(self, reading: EnvironmentReading, adopted: dict[str, dict]) -> None:
        self.reading = reading
        self.adopted = adopted

    def query(self, fact_id: str, fact: dict) -> str:
        kind, _, rest = fact_id.partition(":")
        if kind == FactKind.FIELD:
            model, _, column = rest.rpartition(".")
            table = model.replace(".", "_")
            if table != BuildNames.clean(table) or column != BuildNames.clean(column):
                return ""
            if fact.get("type") in COLUMNLESS_TYPES:
                return f"SELECT count(*) FROM {table}"
            values = f"string_agg(coalesce({column}::text, ''), ',' ORDER BY id)"
            return f"SELECT count(*) || ':' || md5(coalesce({values}, '')) FROM {table}"
        table = ADOPTED_TABLES.get(FactKind(kind)) if kind in set(FactKind) else None
        if table is None or not rest.isdigit():
            return ""
        return f"SELECT (SELECT count(*) FROM {table} WHERE id = {rest}) || ':' || (SELECT count(*) FROM {table})"

    async def take(self) -> dict[str, str]:
        taken = {}
        for fact_id, fact in self.adopted.items():
            sql = self.query(fact_id, fact)
            found = await self.reading.values(sql) if sql else []
            taken[fact_id] = found[0] if found else ""
        return taken

    @staticmethod
    def compare(before: dict[str, str], after: dict[str, str]) -> StepResult:
        changed = sorted(fact_id for fact_id, value in before.items() if not value or after.get(fact_id) != value)
        return StepResult(not changed, ", ".join(changed))
