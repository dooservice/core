"""The shape of the record a ticket was opened from: its states, links and flags, never a value.

Read through a bridge in read mode, and only for the documents the layer knows how to
diagnose. A link is reported as set or empty, a state by its value, a flag as true or
false; an amount, a name, a number or a date never leaves the database.
"""

from __future__ import annotations

from dooservice_protocol import Diagnosis, DocumentKind

from .bridges import BridgeCalls
from .constants import DIAGNOSIS_FIELDS, DIAGNOSIS_LINKS, DOCUMENT_MODELS


class RecordReference:
    """`model,id` as the customer's Odoo sends it; anything else is no reference."""

    def __init__(self, reference: str) -> None:
        model, _, number = reference.partition(",")
        self.model = model.strip()
        self.record_id = int(number) if number.strip().isdigit() else 0

    @property
    def kind(self) -> DocumentKind | None:
        for kind, model in DOCUMENT_MODELS.items():
            if model == self.model and kind in DIAGNOSIS_FIELDS:
                return kind
        return None


class RecordDiagnosis:
    def __init__(self, session: BridgeCalls) -> None:
        self.session = session

    @staticmethod
    def shaped(field: str, value: object) -> str | bool | None:
        if field in DIAGNOSIS_LINKS:
            return bool(value)
        if isinstance(value, bool) or value is None:
            return value
        return str(value) if isinstance(value, str | int) else bool(value)

    async def shape(self, reference: RecordReference) -> dict[str, str | bool | None]:
        kind = reference.kind
        if kind is None or not reference.record_id:
            return {}
        answer = await self.session.call(
            "search_read",
            model=reference.model,
            domain=[["id", "=", reference.record_id]],
            fields=list(DIAGNOSIS_FIELDS[kind]),
            limit=1,
            context={"active_test": False},
        )
        rows: list[dict] = (answer or {}).get("rows") or []
        if not rows:
            return {}
        return {field: self.shaped(field, rows[0].get(field)) for field in DIAGNOSIS_FIELDS[kind] if field in rows[0]}

    @staticmethod
    def summary(shape: dict[str, str | bool | None]) -> Diagnosis:
        checked = [
            f"{field}: {'set' if value is True else 'empty' if value is False else value}"
            for field, value in shape.items()
        ]
        flags = [field for field, value in shape.items() if field in DIAGNOSIS_LINKS and value is False]
        return Diagnosis(checked=checked, flags=flags)
