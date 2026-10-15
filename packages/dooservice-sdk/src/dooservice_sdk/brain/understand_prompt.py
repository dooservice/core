"""What the model is told to read a customer's request back, and how its answer is taken.

It sees the models this Odoo uses, with about how many records each holds, and the names
of the reviewed processes. The kind it gives decides who may approve the request, so a
kind it does not name, or names wrong, is read as the one that reaches furthest.
"""

from __future__ import annotations

from dooservice_protocol import BrainRequestKind

from .constants import UNDERSTAND_MODELS_SHOWN
from .reply import ReplyJson


class UnderstandPrompt:
    #: Told once, before the models. The language is named by its ISO 639-1 code.
    system_text = (
        "A person who uses one company's Odoo describes something they want built. Read it back to them "
        "in plain business words, short, so they can confirm it is what they meant. Say what kind it is: "
        "view for lists, kanban, filters, groupings, boards, reports and computed columns, which only read; "
        "automate for notices by email or activity, scheduled tasks and new fields on a form; "
        "build for new models, integrations, accounting or tax logic and anything else. "
        "Between two kinds, choose the one that reaches further. Name the model it is mainly about, "
        "by its technical name, from the models given. Answer with JSON only: "
        '{"title": "...", "summary": "...", "kind": "view", "model": "sale.order"}. '
        "Write in the language whose ISO 639-1 code is {language}."
    )

    def __init__(self, facts: dict[str, dict], processes: list[str], language: str, screen_model: str) -> None:
        self.facts = facts
        self.processes = processes
        self.language = language or "en"
        self.screen_model = screen_model

    def system(self) -> str:
        return self.system_text.replace("{language}", self.language)

    def models(self) -> list[tuple[str, dict]]:
        found = [(key[len("model:") :], fact) for key, fact in self.facts.items() if fact.get("kind") == "model"]
        return sorted(found, key=lambda item: -int(item[1].get("rows") or 0))[:UNDERSTAND_MODELS_SHOWN]

    def question(self, text: str) -> str:
        lines = ["Models, one per line: technical name | name | about how many records"]
        lines += [f"{model} | {fact.get('name', '')} | {fact.get('rows', 0)}" for model, fact in self.models()]
        if self.processes:
            lines.append(f"Reviewed processes: {', '.join(self.processes)}")
        if self.screen_model:
            lines.append(f"The person is on the screen of the model: {self.screen_model}")
        lines.append(f"Request: {text}")
        return "\n".join(lines)

    def parse(self, answer: str) -> dict:
        document = ReplyJson.document(answer)
        try:
            kind = BrainRequestKind(str(document.get("kind")))
        except ValueError:
            kind = BrainRequestKind.BUILD
        model = str(document.get("model") or "")
        fact = self.facts.get(f"model:{model}")
        return {
            "title": str(document.get("title") or ""),
            "summary": str(document.get("summary") or ""),
            "kind": str(kind),
            "model": model if fact else "",
            "model_name": str(fact.get("name", "")) if fact else "",
            "rows": int(fact.get("rows") or 0) if fact else 0,
        }
