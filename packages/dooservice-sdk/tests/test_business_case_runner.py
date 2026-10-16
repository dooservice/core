"""Cases run through the bridge, each rolled back, and fail by their cause: interpretation, result or error."""

from __future__ import annotations

from dooservice_protocol import CaseStep, DocumentKind, ProcessCase, RunCause
from dooservice_sdk.business.case_runner import CaseRunner
from dooservice_sdk.errors import BridgeClosedError

from .business_forms import Samples
from .fake_bridge import FakeBridge


def confirmed(expect_ok: bool = True) -> FakeBridge:
    return FakeBridge({"create": lambda args: {"id": 7, "xml_id": ""}, "expect": {"ok": expect_ok, "actual": "draft"}})


async def test_a_case_creates_its_records_and_reaches_them_by_document() -> None:
    bridge = confirmed()
    case = Samples.form().cases[0]

    runs = await CaseRunner(bridge).run([case])

    assert [(run.key, run.passed, run.cause) for run in runs] == [("wholesale-down-payment", True, RunCause.PASSED)]
    verbs = [verb for verb, _ in bridge.calls]
    assert verbs == ["test_begin", "create", "create", "call", "expect", "test_end"]
    order = bridge.asked("create")[1]
    assert order["values"] == {"partner_id": {"lookup": {"model": "res.partner", "key": {"name": "Test wholesale"}}}}
    assert bridge.asked("call")[0] == {"model": "sale.order", "method": "action_confirm", "record_id": 7}


async def test_a_check_that_does_not_hold_fails_by_its_result() -> None:
    runs = await CaseRunner(confirmed(expect_ok=False)).run([Samples.form().cases[0]])

    assert (runs[0].passed, runs[0].cause, runs[0].step) == (False, RunCause.RESULT, 4)
    assert "state was 'draft', not 'sale'" in runs[0].detail


async def test_a_name_the_bridge_cannot_find_fails_by_its_interpretation() -> None:
    bridge = confirmed()
    bridge.fail("create", "not_found", "no res.partner matches {'name': 'Nobody'}")

    runs = await CaseRunner(bridge).run([Samples.form().cases[0]])

    assert (runs[0].cause, runs[0].step) == (RunCause.INTERPRETATION, 1)
    assert [verb for verb, _ in bridge.calls][-1] == "test_end", "the transaction is rolled back whatever happened"


async def test_a_step_before_its_record_fails_by_its_interpretation() -> None:
    case = ProcessCase(
        name="Confirms nothing",
        key="nothing",
        interpretation=[CaseStep("call", DocumentKind.SALE_ORDER, method="action_confirm")],
    )

    runs = await CaseRunner(confirmed()).run([case])

    assert runs[0].cause == RunCause.INTERPRETATION
    assert "no sale_order was created before this step" in runs[0].detail


async def test_a_bridge_that_breaks_is_an_error_not_a_verdict() -> None:
    class Broken(FakeBridge):
        async def call(self, verb: str, **args):
            if verb == "create":
                raise BridgeClosedError("acme_test")
            return await super().call(verb, **args)

    runs = await CaseRunner(Broken()).run([Samples.form().cases[0]])

    assert (runs[0].cause, runs[0].step) == (RunCause.ERROR, 0)
