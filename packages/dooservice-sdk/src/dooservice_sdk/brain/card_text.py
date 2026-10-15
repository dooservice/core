"""A value from the model, as text no longer than a piece allows."""

from __future__ import annotations


class Text:
    @staticmethod
    def cut(value: object, limit: int) -> str:
        return str(value).strip()[:limit] if isinstance(value, (str, int, float)) else ""
