"""Configuration steps through the bridge, production compared before them, and the result read back."""

from __future__ import annotations

import pytest

from dooservice_protocol import ConfigScope, ConfigStep, ExpectedConfig
from dooservice_sdk.business.config_applier import ConfigApplier
from dooservice_sdk.business.errors import StepBlockedError
from dooservice_sdk.business.guard import ProductionGuard
from dooservice_sdk.business.verifier import Verifier

from .fake_bridge import FakeBridge


def plan() -> list[ConfigStep]:
    return [
        ConfigStep(1, "create", "payment_term", "30 days", {"note": "net 30"}, label="Create the term"),
        ConfigStep(
            2,
            "set_value",
            "partner",
            "Wholesale",
            {"property_payment_term_id": {"kind": "payment_term", "name": "30 days"}},
            scope=ConfigScope("partner_category", "Wholesale"),
        ),
        ConfigStep(3, "archive", "pricelist", "Old list"),
    ]


def pages(ids: list[int]):
    def answer(args: dict) -> dict:
        offset = args.get("offset", 0)
        rows = [{"id": number} for number in ids[offset : offset + args["limit"]]]
        return {"rows": rows, "total": len(ids), "truncated": offset + len(rows) < len(ids)}

    return answer


async def test_steps_reach_their_targets_by_name_and_a_scope_writes_every_document_of_the_set() -> None:
    bridge = FakeBridge({"resolve_key": {"id": 3, "xml_id": ""}, "search_read": pages(list(range(1, 251)))})

    changed = await ConfigApplier(bridge).apply(plan())

    assert changed == {1: 1, 2: 250, 3: 1}
    assert bridge.asked("create") == [
        {"model": "account.payment.term", "values": {"name": "30 days", "note": "net 30"}}
    ]
    assert bridge.asked("resolve_key") == [{"model": "res.partner.category", "key": {"name": "Wholesale"}}]
    assert [call["domain"] for call in bridge.asked("search_read")] == [[["category_id", "in", [3]]]] * 2
    writes = bridge.asked("write")
    assert len(writes) == 250
    assert writes[0] == {
        "model": "res.partner",
        "record_id": 1,
        "values": {
            "property_payment_term_id": {"lookup": {"model": "account.payment.term", "key": {"name": "30 days"}}}
        },
    }
    assert bridge.asked("archive") == [{"model": "product.pricelist", "key": {"name": "Old list"}}]


async def test_a_blocked_or_refused_step_stops_the_plan_and_names_itself() -> None:
    blocked = plan()
    blocked[1].blocked_reason = "2 records are named «Wholesale»"
    with pytest.raises(StepBlockedError, match="step 2 cannot be applied: 2 records"):
        await ConfigApplier(FakeBridge()).apply(blocked)

    refusing = FakeBridge()
    refusing.fail("archive", "not_found", "no product.pricelist matches")
    with pytest.raises(StepBlockedError, match="step 3 cannot be applied") as failed:
        await ConfigApplier(refusing).apply([plan()[2]])
    assert failed.value.order == 3


async def test_the_guard_reports_what_moved_since_the_rehearsal() -> None:
    peeks = {
        "peek:account.payment.term": {"found": True, "id": 5, "values": {"active": True}},
        "peek:res.partner.category": {"found": True, "id": 3, "values": {"name": "Wholesale", "active": True}},
        "peek:product.pricelist": {"found": False, "reason": "not_found", "values": {}},
    }
    expected = [
        ExpectedConfig("payment_term", "30 days", exists=False),
        ExpectedConfig("partner_category", "Wholesale", {"active": True}),
        ExpectedConfig("pricelist", "Old list", {"active": True}),
    ]

    mismatches = await ProductionGuard(FakeBridge(peeks)).check(expected)

    assert mismatches == ["payment_term «30 days» exists now", "pricelist «Old list» is no longer there"]


async def test_the_verifier_reads_each_step_back() -> None:
    good = FakeBridge(
        {
            "peek:account.payment.term": {"found": True, "values": {"note": "net 30"}},
            "peek:product.pricelist": {"found": True, "values": {"active": False}},
        }
    )
    verified = await Verifier(good).verify(plan())
    assert (verified.verified, verified.failed_step) == (True, None)

    still_active = FakeBridge({"peek": {"found": True, "values": {"active": True, "note": "net 30"}}})
    failed = await Verifier(still_active).verify(plan())
    assert (failed.verified, failed.failed_step, failed.detail) == (False, 3, "pricelist «Old list» is still active")
