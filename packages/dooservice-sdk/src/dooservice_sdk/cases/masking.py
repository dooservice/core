"""Replacing personal data before it reaches a model, and putting it back afterwards.

The map lives here, in the agent, for the length of one turn — never in the runner, which
is the process that talks to the provider, and never in the orchestrator. So a customer's
names, tax numbers, emails and account numbers leave the server as `PARTNER_1` and come
back as `PARTNER_1`, and the only place both halves are known is the machine the data was
already on.

Masking by field and model rather than by pattern: a rule that guessed would mask an
invoice number that looks like a phone, and would miss a name that looks like a word.
"""

from __future__ import annotations

import msgspec


class MaskRule(msgspec.Struct):
    model: str
    fields: list[str]


class Masker:
    def __init__(self, rules: list[MaskRule] | None = None) -> None:
        self.by_model = {rule.model: set(rule.fields) for rule in rules or []}
        self.placeholders: dict[str, str] = {}
        self.originals: dict[str, str] = {}

    def masks(self, model: str) -> bool:
        return model in self.by_model

    def rows(self, model: str, rows: list[dict]) -> list[dict]:
        if not self.masks(model):
            return rows
        fields = self.by_model[model]
        return [{name: self.value(model, name, value, fields) for name, value in row.items()} for row in rows]

    def value(self, model: str, field: str, value, fields: set[str]):
        if field not in fields or not isinstance(value, str) or not value:
            return value
        return self.placeholder(model, value)

    def placeholder(self, model: str, value: str) -> str:
        known = self.placeholders.get(value)
        if known:
            return known
        made = f"{model.rsplit('.', maxsplit=1)[-1].upper()}_{len(self.placeholders) + 1}"
        self.placeholders[value] = made
        self.originals[made] = value
        return made

    def restore(self, text: str) -> str:
        """Put the real values back into what the model wrote.

        What a person reads has to say `Distribuidora Andina` and not `PARTNER_3`, and the
        substitution happens here, on the customer's own machine, on the way out.
        """
        for placeholder, original in self.originals.items():
            text = text.replace(placeholder, original)
        return text

    def answer(self, model: str, result: dict) -> dict:
        masked = dict(result)
        if "rows" in masked and isinstance(masked["rows"], list):
            masked["rows"] = self.rows(model, masked["rows"])
        return masked
