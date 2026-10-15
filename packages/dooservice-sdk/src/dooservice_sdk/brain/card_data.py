"""The pieces of an answer that show data: a chart the customer's Odoo counts, and a short table.

A chart names a model the brain knows and a field to group by, nothing more: its figures
are counted by the customer's Odoo with the person's own access, never here.
"""

from __future__ import annotations

from dooservice_protocol import AnswerCardKind, ChartKind

from .card_text import Text
from .constants import CARD_LABEL_MAX, CARD_TABLE_COLUMNS_MAX, CARD_TABLE_ROWS_MAX, CHART_MEASURE, NAME_CHARACTERS


class DataCards:
    def __init__(self, models: set[str]) -> None:
        self.models = models

    def chart(self, card: dict) -> dict | None:
        model, group_by = str(card.get("model") or ""), str(card.get("group_by") or "")
        if model not in self.models or not group_by or not set(group_by) <= NAME_CHARACTERS:
            return None
        kind = card.get("kind") if card.get("kind") in set(ChartKind) else ChartKind.BAR
        return {
            "type": str(AnswerCardKind.CHART),
            "kind": str(kind),
            "title": Text.cut(card.get("title"), CARD_LABEL_MAX),
            "model": model,
            "group_by": group_by,
            "measure": CHART_MEASURE,
        }

    def table(self, card: dict) -> dict | None:
        columns = [Text.cut(column, CARD_LABEL_MAX) for column in card.get("columns") or []][:CARD_TABLE_COLUMNS_MAX]
        rows = [
            [Text.cut(cell, CARD_LABEL_MAX) for cell in row][: len(columns)]
            for row in card.get("rows") or []
            if isinstance(row, list)
        ][:CARD_TABLE_ROWS_MAX]
        if not columns or not rows:
            return None
        return {
            "type": str(AnswerCardKind.TABLE),
            "title": Text.cut(card.get("title"), CARD_LABEL_MAX),
            "columns": columns,
            "rows": rows,
        }
