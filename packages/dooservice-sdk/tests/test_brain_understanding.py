"""A request is read back with its kind and model, and a kind the model gets wrong reaches furthest.

The kind decides who may approve it; a model that says something else than the three
kinds, or nothing, must not make a request look smaller than it is.
"""

from __future__ import annotations

import json
from pathlib import Path

from dooservice_protocol import BrainUnderstandArgs
from dooservice_sdk.brain import RequestUnderstanding

from .brain_provider import Provider, Server

FACTS = {
    "model:sale.order": {"kind": "model", "name": "Sales Order", "rows": 1200},
    "field:sale.order.channel": {"kind": "field", "name": "Channel", "model": "sale.order"},
}


class Understood:
    def __init__(self, tmp_path: Path, answer: dict) -> None:
        self.server = Server(tmp_path)
        self.server.provider = Provider(answer)
        self.server.store.write(self.server.store.facts, {"facts": FACTS})

    async def run(self, text: str = "I want a board of the orders by channel") -> dict:
        args = BrainUnderstandArgs(project_name="acme", account=self.server.account(), text=text, language="es")
        understanding = RequestUnderstanding(
            self.server.tmp_path / "projects", self.server.sealing, self.server.transport
        )
        return await understanding.run(args)


async def test_the_request_comes_back_with_its_model_and_about_how_many_records(tmp_path: Path) -> None:
    understood = Understood(
        tmp_path, {"title": "Orders by channel", "summary": "A board", "kind": "view", "model": "sale.order"}
    )

    result = await understood.run()

    assert {key: result[key] for key in ("kind", "model", "model_name", "rows")} == {
        "kind": "view",
        "model": "sale.order",
        "model_name": "Sales Order",
        "rows": 1200,
    }
    sent = json.loads(understood.server.provider.requests[0].content)["messages"][0]["content"]
    assert "sale.order | Sales Order | 1200" in sent
    assert "Channel" not in sent, "fields are not needed to read a request back"


async def test_a_kind_that_is_not_one_of_the_three_is_build(tmp_path: Path) -> None:
    result = await Understood(tmp_path, {"title": "x", "kind": "small", "model": "sale.order"}).run()

    assert result["kind"] == "build"


async def test_a_model_this_odoo_does_not_have_is_dropped(tmp_path: Path) -> None:
    result = await Understood(tmp_path, {"title": "x", "kind": "view", "model": "hr.payslip"}).run()

    assert (result["model"], result["rows"]) == ("", 0)
