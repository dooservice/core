"""Which proposed processes are the core of the business, and which stand on nothing.

The Cartographer says what share of the activity each process carries; the ones that add
up to the core share, biggest first, are marked core. A process whose documents are all
of models nobody fills describes Odoo rather than the company, and is dropped.
"""

from __future__ import annotations

from dooservice_protocol import DocumentKind, ProcessFormData, ReadingResult

from .constants import CORE_ACTIVITY_SHARE, DOCUMENT_MODELS
from .keys import SlugKey


class FormEvidence:
    def __init__(self, facts: ReadingResult) -> None:
        self.used = {model for model, rows in facts.models.items() if rows > 0}

    def model_of(self, document: str) -> str:
        try:
            return DOCUMENT_MODELS[DocumentKind(document)]
        except ValueError:
            return ""

    def stands(self, form: ProcessFormData) -> bool:
        return any(self.model_of(item.document) in self.used for item in form.io)


class CoreMarking:
    @staticmethod
    def mark(shares: list[tuple[int, ProcessFormData]]) -> list[ProcessFormData]:
        """Forms by share, biggest first, the first ones that add up to the core share marked core."""
        ranked = sorted(shares, key=lambda item: -item[0])
        covered = 0
        forms = []
        for share, form in ranked:
            form.identity.is_core = covered < CORE_ACTIVITY_SHARE and share > 0
            covered += share
            forms.append(form)
        return forms


class FormCodes:
    """Every proposed form named after its area and its place, `SAL-01`, unless it came with a code."""

    @staticmethod
    def assign(forms: list[ProcessFormData]) -> None:
        counters: dict[str, int] = {}
        for form in forms:
            prefix = str(form.identity.area)[:3].upper()
            counters[prefix] = counters.get(prefix, 0) + 1
            if not form.identity.code:
                form.identity.code = f"{prefix}-{counters[prefix]:02d}"
            form.identity.code = SlugKey.of(form.identity.code).upper()
