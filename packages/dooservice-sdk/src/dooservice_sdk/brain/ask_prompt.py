"""What the model is told to answer a customer, and how its answer is taken back.

It sees the reviewed processes and the earlier turns, never a fact id or a record. A
source it cites must be a step that exists; any other is dropped, and an answer that
cites nothing is not taken as found.
"""

from __future__ import annotations

import json

from dooservice_protocol import BrainTurn

from .reply import ReplyJson


class AskPrompt:
    #: Told once, before the processes. The language is named by its ISO 639-1 code.
    system_text = (
        "You answer the people who use one company's Odoo about how their company works in it. "
        "Answer only from the processes given: the company's consultants reviewed them. "
        "You see no record. Never answer about a particular customer, invoice, employee, amount or person; "
        "say you cannot see records. Use plain business words, no technical names. "
        "If the processes do not answer the question, say so plainly and do not guess. "
        "Cite the steps your answer stands on. Answer with JSON only: "
        '{"answer": "...", "sources": [{"process": "key", "step": 1}], "found": true, "suggest_request": false}. '
        "found is false when the processes do not answer it. suggest_request is true when the person wants a "
        "screen, list, board or report that does not exist. "
        "Write in the language whose ISO 639-1 code is {language}."
    )

    def __init__(self, processes: list[dict], language: str, screen: str) -> None:
        self.processes = processes
        self.language = language or "en"
        self.screen = screen

    def system(self) -> str:
        return self.system_text.replace("{language}", self.language)

    def question(self, question: str, history: list[BrainTurn]) -> str:
        lines = ["Reviewed processes, one JSON per line; steps are numbered from 1:"]
        lines += [json.dumps(process, ensure_ascii=False) for process in self.processes]
        if self.screen:
            lines.append(f"The person is on the screen of: {self.screen}")
        if history:
            lines.append("Earlier in this conversation:")
            lines += [f"{turn.role}: {turn.text}" for turn in history]
        lines.append(f"Question: {question}")
        return "\n".join(lines)

    def parse(self, answer: str) -> dict:
        document = ReplyJson.document(answer)
        sources = []
        for source in document.get("sources") or []:
            cited = self.step(source)
            if cited and cited not in sources:
                sources.append(cited)
        found = bool(document.get("found")) and bool(sources)
        return {
            "answer": str(document.get("answer") or ""),
            "sources": sources,
            "found": found,
            "suggest_request": bool(document.get("suggest_request")),
        }

    def step(self, source: object) -> dict | None:
        if not isinstance(source, dict):
            return None
        for process in self.processes:
            if process["key"] != source.get("process"):
                continue
            number = source.get("step")
            if isinstance(number, int) and 1 <= number <= len(process["steps"]):
                step = process["steps"][number - 1]
                return {"process": process["key"], "name": process["name"], "step": number, "title": step["title"]}
        return None
