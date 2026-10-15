"""What the model is told to propose improvements, and how its answer is taken back.

It reads the memory a consultant reads, numbered, the processes by name and state, and
the proposals already made. What each proposal stands on must be one of those numbers
or processes; a proposal that stands on nothing, or of a kind it may not make, is dropped.
"""

from __future__ import annotations

import json

from dooservice_protocol import BrainRequestKind, ProposalKind

from .reply import ReplyJson


class ProposePrompt:
    #: Told once, before the memory. The language is named by its ISO 639-1 code.
    system_text = (
        "You help the consultants who look after one company's Odoo. From what people asked and could "
        "not get answered, what they requested, what was changed by hand and what was decided, propose a "
        "few concrete improvements. kind is process (review or write a business process), request "
        "(something to build: request_kind is view for screens, boards and reports, automate for notices, "
        "scheduled tasks and new fields) or adopt (take what was made by hand into a module: facts are its "
        "ids). why lists the numbers of the memory entries and the keys of the processes it stands on. "
        "Do not repeat a proposal already made. Answer with JSON only: "
        '{"proposals": [{"kind": "request", "title": "...", "text": "...", "request_kind": "view", '
        '"facts": [], "why": ["m3", "process:quote-to-cash"]}]}. '
        "Write in the language whose ISO 639-1 code is {language}."
    )

    def __init__(self, memory: list[dict], processes: list[dict], made: list[dict], language: str) -> None:
        self.memory = memory
        self.processes = processes
        self.made = made
        self.language = language or "en"

    def system(self) -> str:
        return self.system_text.replace("{language}", self.language)

    def question(self) -> str:
        lines = ["Memory, one per line: number | when | kind | what"]
        for number, entry in enumerate(self.memory, start=1):
            said = entry.get("text") or entry.get("label") or entry.get("subject") or ""
            lines.append(f"m{number} | {entry.get('at', '')} | {entry.get('kind', '')} | {said}")
        lines.append(
            "Processes: "
            + "; ".join(f"process:{p.get('key')} {p.get('name')} [{p.get('state')}]" for p in self.processes)
        )
        lines.append("Already proposed: " + json.dumps([p.get("title") for p in self.made], ensure_ascii=False))
        return "\n".join(lines)

    def parse(self, answer: str) -> list[dict]:
        document = ReplyJson.document(answer)
        kept = []
        for proposal in document.get("proposals") or []:
            if isinstance(proposal, dict) and (clean := self.clean(proposal)):
                kept.append(clean)
        return kept

    def clean(self, proposal: dict) -> dict | None:
        kind = str(proposal.get("kind"))
        if kind not in {str(known) for known in ProposalKind} or not proposal.get("title"):
            return None
        keys = {f"process:{process.get('key')}" for process in self.processes}
        numbers = {f"m{number}": entry.get("at", "") for number, entry in enumerate(self.memory, start=1)}
        why = [str(item) for item in proposal.get("why") or [] if str(item) in keys or str(item) in numbers]
        if not why:
            return None
        request_kind = str(proposal.get("request_kind") or "")
        if kind == ProposalKind.REQUEST and request_kind not in (BrainRequestKind.VIEW, BrainRequestKind.AUTOMATE):
            return None
        facts = [str(fact) for fact in proposal.get("facts") or []] if kind == ProposalKind.ADOPT else []
        return {
            "kind": kind,
            "title": str(proposal["title"]),
            "text": str(proposal.get("text") or ""),
            "request_kind": request_kind if kind == ProposalKind.REQUEST else "",
            "facts": facts,
            "why": [f"memory:{numbers[item]}" if item in numbers else item for item in why],
        }
