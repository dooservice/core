"""The shape every pull request written in a console must have, checked before anything is pushed.

The title is Odoo's commit header, `[TAG] module: summary`; the description has the same
sections in the same order, headed in the language of whoever publishes. A pull request
that breaks them is refused with what is wrong and the template to follow, so the AI agent
that wrote it can fix it and publish again. Nothing reaches GitHub until it passes.
"""

from __future__ import annotations

from ..errors import PullRulesError
from .constants import MODULE_CHARACTERS, OPTIONAL_SECTION, PROBLEMS, SECTIONS, TAGS, TITLE_MAX_LENGTH


class PullRules:
    def __init__(self, language: str) -> None:
        self.language = language[:2].lower() if language[:2].lower() in SECTIONS else "en"
        self.sections = SECTIONS[self.language]
        self.words = PROBLEMS[self.language]

    def check(self, title: str, body: str) -> None:
        """Refuse a written title or description that breaks the rules; an empty one is
        written from the commits instead, and needs no checking."""
        problems = []
        if title:
            problems += self.title_problems(title.strip())
        if body:
            problems += self.body_problems(body)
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
        return problems

    def body_problems(self, body: str) -> list[str]:
        found = self.sections_of(body)
        missing = [section for section in self.sections if section.lower() not in found]
        if missing:
            return [self.words["missing"].format(section=section) for section in missing]
        problems = []
        order = [heading for heading in found if heading in {section.lower() for section in self.sections}]
        if order != [section.lower() for section in self.sections]:
            problems.append(self.words["order"].format(order=", ".join(self.sections)))
        for index, section in enumerate(self.sections):
            if index != OPTIONAL_SECTION and not found[section.lower()]:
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
