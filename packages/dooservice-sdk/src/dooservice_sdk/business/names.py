"""Odoo's names as text, whatever version wrote them.

From Odoo 16 a translatable name is stored as JSON, one text per language; before, as
plain text. The queries hand both over as JSON, and this reads either back as one name.
"""

from __future__ import annotations

from .constants import FALLBACK_LANGUAGE


class OdooName:
    @staticmethod
    def text(value: object) -> str:
        if isinstance(value, str):
            return value
        if isinstance(value, dict):
            if FALLBACK_LANGUAGE in value:
                return str(value[FALLBACK_LANGUAGE])
            return str(next(iter(value.values()), ""))
        return "" if value is None else str(value)
