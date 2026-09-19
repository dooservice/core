"""A test script, step by step, with a bridge that answers whatever the test scripted.

The runner is small and it is where a green report could be a lie: by forgetting to open
the transaction that gets rolled back, by carrying on after something was already false,
or by pointing a step at the wrong record because an alias was resolved loosely.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import pytest

from dooservice_sdk.configuration import ScriptRunner
from dooservice_sdk.errors import BridgeVerbFailedError, ScriptStepError


class FakeBridge:
    def __init__(self, answers: dict | None = None, fails: str = "") -> None:
        self.answers = answers or {}
        self.fails = fails
        self.calls: list[dict] = []
        self.opened = 0
        self.closed = 0

    @asynccontextmanager
    async def script(self):
        self.opened += 1
        try:
            yield self
        finally:
            self.closed += 1

    async def call(self, verb: str, **args):
        self.calls.append({"verb": verb, **args})
        if verb == self.fails:
            raise BridgeVerbFailedError(verb, "odoo_error", "a constraint said no")
        if verb in self.answers:
            return self.answers[verb]
        match verb:
            case "create":
                return {"id": 100 + len(self.calls), "xml_id": "", "after": {}}
            case "expect" | "expect_count":
                return {"ok": True, "actual": 1, "expected": {"equals": 1}}
            case _:
                return {}


def script(*steps, name: str = "A quotation for a wholesaler") -> dict:
    return {"name": name, "steps": list(steps)}


async def test_a_script_runs_inside_a_transaction_that_is_always_closed() -> None:
    """Without this the records a test makes would stay in the customer's database."""
    bridge = FakeBridge()

    await ScriptRunner(bridge).run(script({"expect_count": {"model": "res.partner", "equals": 1}}))

    assert bridge.opened == 1
    assert bridge.closed == 1


async def test_a_step_can_use_what_an_earlier_step_made() -> None:
    bridge = FakeBridge(answers={"create": {"id": 42, "xml_id": "", "after": {}}})

    report = await ScriptRunner(bridge).run(
        script(
            {"given": {"model": "res.partner", "as": "customer", "values": {"name": "Test customer"}}},
            {"do": {"model": "sale.order", "as": "order", "create": {"partner_id": {"ref": "customer"}}}},
            {"do": {"model": "sale.order", "call": "action_confirm", "on": "order"}},
            {"expect": {"model": "sale.order", "of": "order", "field": "amount_total", "equals": 920.0}},
        )
    )

    created = [call for call in bridge.calls if call["verb"] == "create"]
    confirmed = next(call for call in bridge.calls if call["verb"] == "call")
    checked = next(call for call in bridge.calls if call["verb"] == "expect")
    assert created[1]["values"] == {"partner_id": 42}
    assert confirmed["record_id"] == 42
    assert confirmed["method"] == "action_confirm"
    assert checked["record_id"] == 42
    assert report.passed is True
    assert len(report.steps) == 4


async def test_a_step_can_also_name_a_record_that_was_already_there() -> None:
    bridge = FakeBridge()

    await ScriptRunner(bridge).run(
        script({"expect": {"model": "account.tax", "key": {"name": "IGV 18%"}, "field": "amount", "equals": 18.0}})
    )

    checked = bridge.calls[0]
    assert checked["key"] == {"name": "IGV 18%"}
    assert "record_id" not in checked


async def test_the_script_stops_at_the_first_thing_that_is_not_true() -> None:
    """Once one line of the story is false, the rest of it is noise."""
    bridge = FakeBridge(answers={"expect": {"ok": False, "actual": 800.0, "expected": {"equals": 920.0}}})

    report = await ScriptRunner(bridge).run(
        script(
            {"expect": {"model": "sale.order", "key": {"name": "SO001"}, "field": "amount_total", "equals": 920.0}},
            {"expect_count": {"model": "sale.order", "equals": 1}},
        )
    )

    assert report.passed is False
    assert report.failed_at == 1
    assert report.steps[0].actual == 800.0
    assert len(report.steps) == 1
    assert bridge.closed == 1


async def test_a_verb_that_blows_up_is_reported_as_the_step_that_blew_up() -> None:
    bridge = FakeBridge(fails="create")

    report = await ScriptRunner(bridge).run(script({"do": {"model": "sale.order", "create": {"partner_id": 1}}}))

    assert report.passed is False
    assert "a constraint said no" in report.steps[0].error
    assert bridge.closed == 1


async def test_a_step_that_points_at_nothing_is_refused_before_it_runs() -> None:
    bridge = FakeBridge()

    with pytest.raises(ScriptStepError):
        await ScriptRunner(bridge).run(
            script({"expect": {"model": "sale.order", "of": "never_made", "field": "state", "equals": "sale"}})
        )


async def test_a_step_that_is_none_of_the_three_kinds_is_refused() -> None:
    bridge = FakeBridge()

    with pytest.raises(ScriptStepError):
        await ScriptRunner(bridge).run(script({"hope": {"model": "sale.order"}}))
