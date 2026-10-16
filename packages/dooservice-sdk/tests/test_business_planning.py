"""The Functional's plan: every target found by name on production, exactly once, or blocked; every
step with its inverse."""

from __future__ import annotations

from pathlib import Path

from dooservice_protocol import PlanArgs
from dooservice_sdk.business.planning import Planning

from .business_agents_support import plan_answer, ticket
from .business_checkout import Checkout
from .business_forms import Samples
from .business_provider import Provider, SealedKeys
from .fake_bridge import FakeBridge, FakeBridges


def totals(found: dict[str, int]):
    def answer(args: dict) -> dict:
        name = args["domain"][0][2]
        return {"rows": [], "total": found.get(name, 0)}

    return answer


async def test_targets_resolve_by_name_and_inverses_are_filled(tmp_path: Path) -> None:
    keys = SealedKeys(tmp_path)
    bridge = FakeBridge({"search_read": totals({"Wholesale": 1, "30 days": 0, "Immediate Payment": 1})})
    bridges = FakeBridges(bridge)
    provider = Provider(plan_answer())
    args = PlanArgs(ticket("change"), Samples.form(), Samples.reading(), keys.account())

    result = await Planning(keys.sealing, bridges, provider.transport).run(args, Checkout.make(tmp_path), "acme")

    assert bridges.opened == [("read", "acme")]
    create, scoped = result.steps
    assert (create.order, create.matches, create.blocked_reason) == (1, 0, "")
    assert create.inverse is not None
    assert scoped.inverse is not None
    assert (create.inverse.action, create.inverse.target_name) == ("archive", "30 days")
    assert (scoped.matches, scoped.blocked_reason) == (1, "")
    assert scoped.inverse.values == {"property_payment_term_id": {"kind": "payment_term", "name": "Immediate Payment"}}
    assert result.new_case is not None
    assert result.new_case.key == "wholesale-pays-at-30-days"
    assert result.needs_dev is False
    asked = [call["model"] for call in bridge.asked("search_read")]
    assert asked == ["account.payment.term", "res.partner", "res.partner.category"]


async def test_zero_or_many_matches_block_the_step(tmp_path: Path) -> None:
    keys = SealedKeys(tmp_path)
    bridges = FakeBridges(FakeBridge({"search_read": totals({"Wholesale": 2, "30 days": 1})}))
    provider = Provider(plan_answer())

    result = await Planning(keys.sealing, bridges, provider.transport).run(
        PlanArgs(ticket("change"), Samples.form(), Samples.reading(), keys.account()), Checkout.make(tmp_path), "acme"
    )

    assert result.steps[0].blocked_reason == "a payment_term named «30 days» already exists"
    assert result.steps[1].blocked_reason == "2 records match the set «Wholesale»"


async def test_without_production_to_read_every_step_is_blocked(tmp_path: Path) -> None:
    keys = SealedKeys(tmp_path)
    provider = Provider(plan_answer())

    result = await Planning(keys.sealing, None, provider.transport).run(
        PlanArgs(ticket("change"), Samples.form(), Samples.reading(), keys.account())
    )

    assert {step.blocked_reason for step in result.steps} == {"production could not be read to check the names"}
