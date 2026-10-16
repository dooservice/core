"""Short keys made from names, for processes and cases: lower case, letters, digits and dashes."""

from __future__ import annotations

from .constants import KEY_CHARACTERS, KEY_MAX_LENGTH


class SlugKey:
    @staticmethod
    def of(text: str, fallback: str = "item") -> str:
        lowered = text.lower().replace(" ", "-").replace("_", "-")
        kept = "".join(character for character in lowered if character in KEY_CHARACTERS)
        while "--" in kept:
            kept = kept.replace("--", "-")
        return kept.strip("-")[:KEY_MAX_LENGTH] or fallback
