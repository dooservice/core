"""Support answers from the reviewed form, reads the record's shape through the bridge, and never guesses."""

from __future__ import annotations

from pathlib import Path

from dooservice_protocol import AnswerArgs
from dooservice_sdk.business.answering import Answering

from .business_agents_support import ticket
from .business_checkout import Checkout
from .business_provider import Provider, SealedKeys
from .fake_bridge import FakeBridge, FakeBridges

SHAPE_ROW = {"state": "draft", "invoice_origin": False, "partner_id": [7, "Acme"], "payment_state": "not_paid"}


async def test_support_reads_the_record_shape_through_the_bridge_and_cites_steps(tmp_path: Path) -> None:
    keys = SealedKeys(tmp_path)
    bridge = FakeBridge({"search_read": {"rows": [SHAPE_ROW], "total": 1}})
    bridges = FakeBridges(bridge)
    answer = {
        "text": "It was created from Invoicing, not from the order.",
        "sources": [{"process_code": "SAL-02", "step_order": 2}, {"process_code": "SAL-02", "step_order": 9}],
        "resolved_question": True,
    }
    provider = Provider(answer)
    args = AnswerArgs(ticket(), keys.account(), environment="e", record_ref="account.move,1184")

    result = await Answering(keys.sealing, bridges, provider.transport).run(args, Checkout.make(tmp_path), "acme")

    assert bridges.opened == [("read", "acme")]
    asked = bridge.asked("search_read")[0]
    assert asked["domain"] == [["id", "=", 1184]]
    assert "amount_total" not in asked["fields"]
    shape = {"state": "draft", "payment_state": "not_paid", "invoice_origin": False, "partner_id": True}
    assert args.context.record_shape == shape
    assert "Acme" not in provider.shown()["question"]
    assert '"partner_id":true' in provider.shown()["question"]
    assert [(source.step_order, source.title) for source in result.sources] == [(2, "issues a 30 % down payment")]
    assert result.resolved_question is True
    assert result.diagnosis.checked == [
        "state: draft",
        "payment_state: not_paid",
        "invoice_origin: empty",
        "partner_id: set",
    ]
    assert result.diagnosis.flags == ["invoice_origin"]


async def test_without_a_reviewed_form_nothing_is_asked_or_spent(tmp_path: Path) -> None:
    keys = SealedKeys(tmp_path)
    provider = Provider({"text": "I think so", "sources": [], "resolved_question": True})

    result = await Answering(keys.sealing, None, provider.transport).run(
        AnswerArgs(ticket(with_form=False), keys.account())
    )

    assert result.resolved_question is False
    assert provider.requests == []


async def test_an_answer_that_cites_no_step_does_not_resolve_the_question(tmp_path: Path) -> None:
    keys = SealedKeys(tmp_path)
    provider = Provider({"text": "I think so", "sources": [], "resolved_question": True})

    result = await Answering(keys.sealing, None, provider.transport).run(AnswerArgs(ticket(), keys.account()))

    assert result.resolved_question is False
    assert len(provider.requests) == 1
