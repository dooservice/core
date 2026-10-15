"""What the model is told to draft processes, and how its answer is taken back.

The model sees the facts and nothing else: ids, names, settings and counts, never a record.
Its answer is JSON; a step may only point at facts that exist, any other id is dropped,
and a process that stands on no model holding records is dropped whole.
"""

from __future__ import annotations

import json

from .constants import DRAFT_FACTS_PER_KIND, PROCESS_KEY_CHARACTERS, PROCESS_KEY_MAX_LENGTH
from .evidence import ProcessEvidence
from .reply import ReplyJson


class DraftPrompt:
    #: Told once, before the facts. The language is named by its ISO 639-1 code.
    system_text = (
        "You write down how one particular company works in its Odoo, for the people who run it and the consultants "
        "who look after it. This is the record of this company's own way of working, not a description of Odoo. "
        "Describe only what the facts show this company does: the models that hold records, how those records are "
        "spread (`usage`: by state, journal, plan, document type, payment method, stage), the settings that name its "
        "own way of working (journals, plans, follow-up levels, mail templates), the automations and scheduled tasks "
        "that are active, and what its own modules define. An installed module whose models hold no records is not a "
        "process of this company: leave it out. Never write what Odoo can do in general, and never a step the facts "
        "do not show: with no delivery orders, bank statement lines or assets, do not mention them. "
        "Write one process per real flow of work, from where it starts to where it ends, such as from the sale to "
        "the money received, not one per Odoo application; fewer accurate processes rather than many. Every step "
        "says something only this company has: a figure from the usage, the name of one of its journals, plans or "
        "levels, an automation that runs. Plain business words, no technical names of models or fields; the names "
        "of the company's own configuration are welcome. Each step lists the ids of the facts it stands on, and "
        "every process stands on at least one model that holds records. Use only ids from the facts. "
        "Answer with JSON only: "
        '{"processes": [{"key": "short-slug", "name": "...", "areas": ["..."], "summary": "...", '
        '"steps": [{"title": "...", "text": "...", "facts": ["model:sale.order"]}]}]}. '
        "Write in the language whose ISO 639-1 code is {language}."
    )

    def __init__(self, facts: dict[str, dict], language: str) -> None:
        self.facts = facts
        self.language = language or "en"
        self.evidence = ProcessEvidence(facts)

    def system(self) -> str:
        return self.system_text.replace("{language}", self.language)

    def question(self, redraft: list[dict], only: bool = True) -> str:
        """`only`: rewrite just these processes; otherwise describe all anew, keeping these keys for the same flows."""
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
            lines.append(
                "Rewrite only these processes, keeping their keys:"
                if only
                else "Describe every process anew. These were reviewed: keep a key when you describe that same flow:"
            )
            lines.extend(
                json.dumps({key: process.get(key) for key in ("key", "name", "summary")}, ensure_ascii=False)
                for process in redraft
            )
        return "\n".join(lines)

    def parse(self, answer: str) -> list[dict]:
        document = ReplyJson.document(answer)
        cleaned = [
            self.clean(process)
            for process in document.get("processes", [])
            if isinstance(process, dict) and process.get("name")
        ]
        return [process for process in cleaned if self.evidence.stands(process)]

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
