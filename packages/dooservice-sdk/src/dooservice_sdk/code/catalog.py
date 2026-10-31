"""What a pull request's description says in the language of whoever publishes it.

The words come from dooservice/locales, a submodule of this package: `<code>/pull-request.json`
for each language `languages.json` lists. English is the reference and fills whatever
another language lacks. The title, the code and the commits stay in English: only what a
person reads in the description follows their language.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import ClassVar

from .constants import DEFAULT_LANGUAGE, PULL_REQUEST_LOCALE, SECTION_KEYS

LOCALES = Path(__file__).parent.parent / "locales"


class PullCatalog:
    loaded: ClassVar[dict[str, dict[str, dict[str, str]]]] = {}

    def __init__(self, language: str) -> None:
        code = language.replace("_", "-").partition("-")[0].lower()
        self.language = code if code in self.languages() else DEFAULT_LANGUAGE
        reference = self.read(DEFAULT_LANGUAGE)
        own = self.read(self.language)
        self.words = {**reference["words"], **own.get("words", {})}
        named = {**reference["sections"], **own.get("sections", {})}
        self.sections = tuple(named[key] for key in SECTION_KEYS)

    @classmethod
    def read(cls, code: str) -> dict[str, dict[str, str]]:
        if code not in cls.loaded:
            path = LOCALES / code / PULL_REQUEST_LOCALE
            cls.loaded[code] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        return cls.loaded[code]

    @classmethod
    def languages(cls) -> list[str]:
        """The languages the platform offers, as dooservice/locales lists them."""
        listed = json.loads((LOCALES / "languages.json").read_text(encoding="utf-8"))
        return [entry["code"] for entry in listed]

    @classmethod
    def signature_marks(cls) -> tuple[str, ...]:
        """How a signature begins in every language, to refuse one written by hand."""
        return tuple(cls(code).words["signature_mark"].lower() for code in cls.languages())
