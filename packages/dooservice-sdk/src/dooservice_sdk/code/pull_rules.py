"""The shape every pull request written in a console must have, checked before anything is pushed.

Both are required. The title is Odoo's commit header, `[TAG] module: summary`, with no
final period, in English; the description has the same sections in the same order, headed
in the language of whoever publishes, and no signature: the platform adds its own. A pull request
that breaks them is refused with what is wrong and the template to follow, so the AI agent
that wrote it can fix it and publish again. Nothing reaches GitHub until it passes.
"""

from __future__ import annotations

from ..errors import PullRulesError
from .catalog import PullCatalog
from .constants import (
    MODULE_CHARACTERS,
    OPTIONAL_SECTION,
    PROBLEMS,
    SECTION_KEYS,
    SIGNATURE_MARKS,
    TAGS,
    TITLE_MAX_LENGTH,
)


class PullRules:
    def __init__(self, language: str) -> None:
        self.sections = PullCatalog(language).sections
        self.optional = SECTION_KEYS.index(OPTIONAL_SECTION)
        self.marks = SIGNATURE_MARKS + PullCatalog.signature_marks()
        self.words = PROBLEMS

    def check(self, title: str, body: str) -> None:
        """Refuse a title or description that is missing or breaks the rules."""
        problems = self.title_problems(title.strip()) if title.strip() else [self.words["title_missing"]]
        problems += self.body_problems(body) if body.strip() else [self.words["body_missing"]]
        if problems:
            raise PullRulesError(self.explained(problems))

    def title_problems(self, title: str) -> list[str]:
        problems = []
        if len(title) > TITLE_MAX_LENGTH:
            problems.append(self.words["title_length"].format(length=len(title), limit=TITLE_MAX_LENGTH))
        tag, closed, rest = title.removeprefix("[").partition("] ")
        modules, separated, summary = rest.partition(": ")
        if not title.startswith("[") or not closed or not separated:
            return [*problems, self.words["title_shape"]]
        if tag not in TAGS:
            problems.append(self.words["title_tag"].format(tags=", ".join(TAGS)))
        if not modules.strip() or not set(modules) <= MODULE_CHARACTERS:
            problems.append(self.words["title_modules"])
        if not summary.strip():
            problems.append(self.words["title_summary"])
        if title.endswith("."):
            problems.append(self.words["title_period"])
        return problems

    def body_problems(self, body: str) -> list[str]:
        found = self.sections_of(body)
        missing = [section for section in self.sections if section.lower() not in found]
        if missing:
            return [self.words["missing"].format(section=section) for section in missing]
        problems = []
        if any(mark in body.lower() for mark in self.marks):
            problems.append(self.words["signed"])
        order = [heading for heading in found if heading in {section.lower() for section in self.sections}]
        if order != [section.lower() for section in self.sections]:
            problems.append(self.words["order"].format(order=", ".join(self.sections)))
        for index, section in enumerate(self.sections):
            if index != self.optional and not found[section.lower()]:
                problems.append(self.words["empty"].format(section=section))
        return problems

    @staticmethod
    def sections_of(body: str) -> dict[str, str]:
        """Each `## heading` of the description, lowercased, with the text under it."""
        found: dict[str, str] = {}
        current = None
        for line in body.splitlines():
            if line.startswith("## "):
                current = line.removeprefix("## ").strip().lower()
                found[current] = ""
            elif current is not None:
                found[current] += line.strip()
        return found

    def template(self) -> str:
        return "\n".join(f"## {section}\n…" for section in self.sections)

    def explained(self, problems: list[str]) -> str:
        listed = "\n".join(f"- {problem}" for problem in problems)
        example = f"{self.words['template']}\n[FIX] module: summary\n\n{self.template()}"
        return f"{self.words['intro']}\n{listed}\n\n{example}"
