"""What a pull request's description says in the language of whoever publishes it.

One TOML file per language in `locales/`, named by its two-letter code; English is the
reference and fills whatever another file lacks. The title, the code and the commits stay
in English: only what a person reads in the description follows their language.
"""

from __future__ import annotations

from pathlib import Path
import tomllib
from typing import ClassVar

from .constants import DEFAULT_LANGUAGE, SECTION_KEYS

LOCALES = Path(__file__).parent / "locales"


class PullCatalog:
    loaded: ClassVar[dict[str, dict[str, dict[str, str]]]] = {}

    def __init__(self, language: str) -> None:
        code = language.replace("_", "-").partition("-")[0].lower()
        self.language = code if code.isalpha() and (LOCALES / f"{code}.toml").is_file() else DEFAULT_LANGUAGE
        reference = self.read(DEFAULT_LANGUAGE)
        own = self.read(self.language)
        self.words = {**reference["words"], **own.get("words", {})}
        named = {**reference["sections"], **own.get("sections", {})}
        self.sections = tuple(named[key] for key in SECTION_KEYS)

    @classmethod
    def read(cls, code: str) -> dict[str, dict[str, str]]:
        if code not in cls.loaded:
            cls.loaded[code] = tomllib.loads((LOCALES / f"{code}.toml").read_text(encoding="utf-8"))
        return cls.loaded[code]

    @classmethod
    def languages(cls) -> list[str]:
        return sorted(path.stem for path in LOCALES.glob("*.toml"))

    @classmethod
    def signature_marks(cls) -> tuple[str, ...]:
        """How a signature begins in every language, to refuse one written by hand."""
        return tuple(cls(code).words["signature_mark"].lower() for code in cls.languages())
