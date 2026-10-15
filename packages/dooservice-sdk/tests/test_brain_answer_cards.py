"""An answer's pieces are kept only as the customer's Odoo can draw them: the catalogue, cut
to size, a diagram rebuilt from the reviewed process, a chart only of a model the brain
knows, and a draft only when a request is suggested."""

from __future__ import annotations

import json

from dooservice_sdk.brain.ask_prompt import AskPrompt
from dooservice_sdk.brain.cards import AnswerCards

PROCESSES = [
    {"key": "subscriptions", "name": "Recurring subscriptions", "steps": [{"title": "Sell"}, {"title": "Invoice"}]},
]


class TestAnswerCards:
    def test_unknown_pieces_and_short_choices_are_dropped(self) -> None:
        cards = AnswerCards(PROCESSES, {"sale.order"}).kept(
            [
                {"type": "video", "url": "x"},
                {"type": "choice", "id": "what", "title": "What?", "options": [{"value": "a", "label": "Only one"}]},
                {"type": "choice", "id": "what", "title": "What?", "options": [{"label": "List"}, {"label": "Board"}]},
            ]
        )

        assert [card["type"] for card in cards] == ["choice"]
        assert [option["value"] for option in cards[0]["options"]] == ["List", "Board"]

    def test_a_diagram_comes_from_the_reviewed_process(self) -> None:
        cards = AnswerCards(PROCESSES, set()).kept(
            [
                {"type": "flow", "process": "subscriptions", "steps": [{"title": "Invented"}]},
                {"type": "flow", "process": "nope"},
            ]
        )

        assert cards == [
            {
                "type": "flow",
                "process": "subscriptions",
                "title": "Recurring subscriptions",
                "steps": [{"title": "Sell"}, {"title": "Invoice"}],
            }
        ]

    def test_a_chart_only_counts_a_known_model(self) -> None:
        cards = AnswerCards(PROCESSES, {"sale.order"}).kept(
            [
                {
                    "type": "chart",
                    "kind": "pie",
                    "model": "sale.order",
                    "group_by": "plan_id",
                    "measure": "amount_total",
                },
                {"type": "chart", "model": "res.partner", "group_by": "country_id"},
                {"type": "chart", "model": "sale.order", "group_by": "x; drop table"},
            ]
        )

        assert cards == [
            {
                "type": "chart",
                "kind": "pie",
                "title": "",
                "model": "sale.order",
                "group_by": "plan_id",
                "measure": "__count",
            }
        ]

    def test_no_more_than_three_pieces(self) -> None:
        table = {"type": "table", "columns": ["A"], "rows": [["1"]]}

        assert len(AnswerCards(PROCESSES, set()).kept([table] * 5)) == 3


class TestAskPromptCards:
    def test_a_draft_is_kept_only_with_a_request_suggested(self) -> None:
        prompt = AskPrompt(PROCESSES, "es", "", ["sale.order"])
        draft = {"type": "draft", "title": "Subscriptions report", "text": "A board of subscriptions"}
        reply = {"answer": "No.", "sources": [{"process": "subscriptions", "step": 1}], "found": True, "cards": [draft]}

        assert prompt.parse(json.dumps({**reply, "suggest_request": False}))["cards"] == []
        assert prompt.parse(json.dumps({**reply, "suggest_request": True}))["cards"] == [draft]

    def test_the_chartable_models_are_told(self) -> None:
        assert "Chartable models: sale.order" in AskPrompt(PROCESSES, "es", "", ["sale.order"]).question("?", [])
