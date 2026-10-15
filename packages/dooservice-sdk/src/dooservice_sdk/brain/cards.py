"""The pieces of an answer, kept only as the customer's Odoo can draw them.

The model proposes; this keeps what is in the catalogue, cuts what is too long and drops
the rest. A process diagram is rebuilt from the reviewed process itself, not from what the
model wrote; the pieces that show data are `DataCards`.
"""

from __future__ import annotations

from dooservice_protocol import AnswerCardKind, FieldKind

from .card_data import DataCards
from .card_text import Text
from .constants import (
    CARD_HINT_MAX,
    CARD_ID_MAX,
    CARD_LABEL_MAX,
    CARD_OPTIONS_MAX,
    CARD_OPTIONS_MIN,
    CARD_TEXT_MAX,
    CARDS_MAX,
)


class AnswerCards:
    def __init__(self, processes: list[dict], models: set[str]) -> None:
        self.processes = {process["key"]: process for process in processes}
        self.data = DataCards(models)

    def kept(self, proposed: object) -> list[dict]:
        cards = []
        for card in proposed if isinstance(proposed, list) else []:
            kept = self.card(card) if isinstance(card, dict) else None
            if kept is not None:
                cards.append(kept)
        return cards[:CARDS_MAX]

    def card(self, card: dict) -> dict | None:
        match card.get("type"):
            case AnswerCardKind.CHOICE | AnswerCardKind.MULTI:
                return self.choice(card)
            case AnswerCardKind.FIELD:
                kind = card.get("kind") if card.get("kind") in set(FieldKind) else FieldKind.TEXT
                return {
                    **self.titled(card),
                    "kind": str(kind),
                    "placeholder": Text.cut(card.get("placeholder"), CARD_LABEL_MAX),
                }
            case AnswerCardKind.DRAFT:
                return self.draft(card)
            case AnswerCardKind.FLOW:
                return self.flow(card)
            case AnswerCardKind.CHART:
                return self.data.chart(card)
            case AnswerCardKind.TABLE:
                return self.data.table(card)
            case _:
                return None

    def titled(self, card: dict) -> dict:
        return {
            "type": str(card["type"]),
            "id": Text.cut(card.get("id"), CARD_ID_MAX) or str(card["type"]),
            "title": Text.cut(card.get("title"), CARD_LABEL_MAX),
        }

    def choice(self, card: dict) -> dict | None:
        options = [
            {
                "value": Text.cut(option.get("value"), CARD_ID_MAX) or Text.cut(option.get("label"), CARD_ID_MAX),
                "label": Text.cut(option.get("label"), CARD_LABEL_MAX),
                "hint": Text.cut(option.get("hint"), CARD_HINT_MAX),
            }
            for option in card.get("options") or []
            if isinstance(option, dict) and Text.cut(option.get("label"), CARD_LABEL_MAX)
        ][:CARD_OPTIONS_MAX]
        if len(options) < CARD_OPTIONS_MIN:
            return None
        return {**self.titled(card), "options": options}

    def draft(self, card: dict) -> dict | None:
        text = Text.cut(card.get("text"), CARD_TEXT_MAX)
        if not text:
            return None
        return {"type": str(AnswerCardKind.DRAFT), "title": Text.cut(card.get("title"), CARD_LABEL_MAX), "text": text}

    def flow(self, card: dict) -> dict | None:
        process = self.processes.get(str(card.get("process") or ""))
        if process is None:
            return None
        steps = [{"title": Text.cut(step.get("title"), CARD_LABEL_MAX)} for step in process.get("steps", [])]
        return {"type": str(AnswerCardKind.FLOW), "process": process["key"], "title": process["name"], "steps": steps}
