"""A customer's question is answered from the reviewed processes, and from nothing else.

A draft has not been checked by anybody, so the customer is not told about it. With
nothing reviewed the model is not asked at all. What the model cites must exist, and a
question left unanswered is written to the memory for a consultant to see.
"""

from __future__ import annotations

import json
from pathlib import Path

from dooservice_protocol import BrainAskArgs, BrainTurn
from dooservice_sdk.brain import BrainAnswering
from dooservice_sdk.brain.memory import BrainMemory

from .brain_provider import Provider, Server

FACTS = {
    "model:sale.order": {"kind": "model", "name": "Sales Order", "rows": 1200},
    "module:sale": {"kind": "module", "name": "Sales", "origin": "odoo"},
}
STEPS = [{"title": "Confirm the quotation", "text": "Sales confirms it.", "facts": ["model:sale.order"]}]
PROCESSES = [
    {"key": "quote-to-cash", "name": "Quote to cash", "state": "reviewed", "steps": STEPS, "language": "es"},
    {"key": "payroll", "name": "Payroll", "state": "draft", "steps": [{"title": "Pay", "text": "", "facts": []}]},
]
ANSWERED = {
    "answer": "Sales confirms the quotation.",
    "sources": [{"process": "quote-to-cash", "step": 1}, {"process": "payroll", "step": 1}, {"process": "x"}],
    "found": True,
    "suggest_request": False,
}


class Asked:
    def __init__(self, tmp_path: Path, answer: dict, processes: list[dict] = PROCESSES) -> None:
        self.server = Server(tmp_path)
        self.server.provider = Provider(answer)
        self.server.store.write(self.server.store.facts, {"facts": FACTS})
        self.server.store.write(self.server.store.processes, {"processes": processes})

    async def ask(
        self,
        question: str = "How is an order confirmed?",
        screen_model: str = "",
        history: list[BrainTurn] | None = None,
    ) -> dict:
        args = BrainAskArgs("acme", self.server.account(), question, screen_model=screen_model, history=history or [])
        answering = BrainAnswering(self.server.tmp_path / "projects", self.server.sealing, self.server.transport)
        return await answering.run(args)

    def question_sent(self) -> str:
        return json.loads(self.server.provider.requests[0].content)["messages"][0]["content"]


async def test_the_answer_cites_only_reviewed_steps_that_exist(tmp_path: Path) -> None:
    asked = Asked(tmp_path, ANSWERED)

    result = await asked.ask(screen_model="sale.order")

    assert result["found"] is True
    assert result["sources"] == [
        {"process": "quote-to-cash", "name": "Quote to cash", "step": 1, "title": STEPS[0]["title"]}
    ]
    assert result["usage"]["input_tokens"] == 900


async def test_the_model_sees_no_draft_and_no_fact_id(tmp_path: Path) -> None:
    asked = Asked(tmp_path, ANSWERED)

    await asked.ask(screen_model="sale.order", history=[BrainTurn("customer", "Hello")])

    sent = asked.question_sent()
    assert "Payroll" not in sent
    assert "model:sale.order" not in sent
    assert "The person is on the screen of: Sales Order" in sent
    assert "customer: Hello" in sent


async def test_with_nothing_reviewed_the_model_is_not_asked(tmp_path: Path) -> None:
    asked = Asked(tmp_path, ANSWERED, processes=[PROCESSES[1]])

    result = await asked.ask()

    assert result == {
        "called": False,
        "found": False,
        "answer": "",
        "sources": [],
        "suggest_request": False,
        "cards": [],
    }
    assert asked.server.provider.requests == []


async def test_an_unanswered_question_is_left_in_the_memory(tmp_path: Path) -> None:
    asked = Asked(tmp_path, {"answer": "The processes do not say.", "sources": [], "found": True})

    result = await asked.ask("Who approves discounts?")

    assert result["found"] is False, "an answer that cites nothing is not found"
    entry = BrainMemory(asked.server.store).entries()[0]
    assert (entry["kind"], entry["text"]) == ("unanswered", "Who approves discounts?")
