"""What the model is told to draft processes, and how its answer is taken back.

The model sees the facts and nothing else: ids, names and settings, never a record. Its
answer is JSON; a step may only point at facts that exist, and any other id is dropped.
"""

from __future__ import annotations

import json

from .constants import DRAFT_FACTS_PER_KIND, PROCESS_KEY_CHARACTERS, PROCESS_KEY_MAX_LENGTH
from .errors import AiReplyError


class DraftPrompt:
    #: Told once, before the facts. The language is named by its ISO 639-1 code.
    system_text = (
        "You document how one company's Odoo works, for the people who run the business. "
        "From the facts given, describe its main business processes, from start to end. Write for the business: "
        "plain words, no technical names in the text. Each step lists the ids of the facts it stands on. "
        "Use only ids from the facts. Do not invent what the facts do not show. Answer with JSON only: "
        '{"processes": [{"key": "short-slug", "name": "...", "areas": ["..."], "summary": "...", '
        '"steps": [{"title": "...", "text": "...", "facts": ["module:sale"]}]}]}. '
        "Write in the language whose ISO 639-1 code is {language}."
    )

    def __init__(self, facts: dict[str, dict], language: str) -> None:
        self.facts = facts
        self.language = language or "en"

    def system(self) -> str:
        return self.system_text.replace("{language}", self.language)

    def question(self, redraft: list[dict]) -> str:
        by_kind: dict[str, list[tuple[str, dict]]] = {}
        for fact_id, fact in self.facts.items():
            by_kind.setdefault(str(fact.get("kind")), []).append((fact_id, fact))
        lines = ["Facts, one per line: id | name | details"]
        for kind in sorted(by_kind):
            ranked = sorted(by_kind[kind], key=lambda item: -int(item[1].get("rows") or 0))
            for fact_id, fact in ranked[:DRAFT_FACTS_PER_KIND]:
                details = {key: value for key, value in fact.items() if key not in ("kind", "name") and value}
                lines.append(f"{fact_id} | {fact.get('name', '')} | {json.dumps(details, ensure_ascii=False)}")
        if redraft:
            lines.append("Rewrite only these processes, keeping their keys:")
            lines.extend(
                json.dumps({key: process.get(key) for key in ("key", "name", "summary")}, ensure_ascii=False)
                for process in redraft
            )
        return "\n".join(lines)

    def parse(self, answer: str) -> list[dict]:
        start, end = answer.find("{"), answer.rfind("}")
        if start < 0 or end <= start:
            raise AiReplyError("no JSON in the answer")
        try:
            document = json.loads(answer[start : end + 1])
        except ValueError as error:
            raise AiReplyError(str(error)) from error
        drafted = []
        for process in document.get("processes", []) if isinstance(document, dict) else []:
            if isinstance(process, dict) and process.get("name"):
                drafted.append(self.clean(process))
        return drafted

    def clean(self, process: dict) -> dict:
        key = (
            "".join(
                c
                for c in str(process.get("key") or process["name"]).lower().replace(" ", "-")
                if c in PROCESS_KEY_CHARACTERS
            ).strip("-")[:PROCESS_KEY_MAX_LENGTH]
            or "process"
        )
        steps = [
            {
                "title": str(step.get("title", "")),
                "text": str(step.get("text", "")),
                "facts": [fact for fact in step.get("facts", []) if fact in self.facts],
            }
            for step in process.get("steps", [])
            if isinstance(step, dict)
        ]
        areas = [str(area) for area in process.get("areas", []) if isinstance(area, str)]
        return {
            "key": key,
            "name": str(process["name"]),
            "areas": areas,
            "summary": str(process.get("summary", "")),
            "steps": steps,
        }
