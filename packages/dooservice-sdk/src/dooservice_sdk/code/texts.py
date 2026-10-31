"""The description a pull request goes out with: what its author wrote, then who asked for
it, the tests run in the console and where it was published from, signed as Dooservice's,
in the language of whoever published."""

from __future__ import annotations

from .constants import WORDS
from .models import TestRun


class PullTexts:
    def __init__(self, language: str, environment: str) -> None:
        self.words = WORDS.get(language[:2].lower(), WORDS["en"])
        self.environment = environment

    def body(self, written: str, requested_by: str, tests: list[TestRun]) -> str:
        parts = [written.rstrip()]
        if tests:
            parts.append(self.tested(tests))
        footer = self.words["branch"].format(environment=self.environment)
        if requested_by:
            footer = f"{self.words['requested_by'].format(name=requested_by)} {footer}"
        parts.append(footer)
        return self.signed("\n\n".join(parts))

    def tested(self, tests: list[TestRun]) -> str:
        listed = []
        for run in tests:
            verdict = self.words["passed"] if run.passed else self.words["failed"]
            when = f", {run.at}" if run.at else ""
            listed.append(f"- `{run.modules}`: {verdict} ({run.seconds} s{when})")
        return "\n".join([self.words["tests"], *listed])

    def signed(self, body: str) -> str:
        return f"{body.rstrip()}\n\n---\n{self.words['signature']}"
