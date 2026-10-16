"""Reception and the Cartographer's cases: each answers in its struct, from what it was given."""

from __future__ import annotations

from pathlib import Path

from dooservice_protocol import CasesArgs, ClassifyArgs, FormSummary, UnderstandArgs
from dooservice_sdk.business.cases import Casing
from dooservice_sdk.business.classifying import Classifying
from dooservice_sdk.business.understanding import Understanding

from .business_agents_support import ticket
from .business_forms import Samples
from .business_provider import Provider, SealedKeys


async def test_reception_classifies_against_the_known_forms(tmp_path: Path) -> None:
    keys = SealedKeys(tmp_path)
    answer = {"kind": "incident", "level": 0, "process_code": "SAL-02", "step_order": 2, "duplicate_of_hint": "Other"}
    provider = Provider(answer)
    index = [FormSummary("SAL-02", "Wholesale", "sales", ["confirm", "down payment"])]
    args = ClassifyArgs(ticket(), keys.account(), index, ["Returns"])

    result = await Classifying(keys.sealing, provider.transport).run(args)

    assert (result.kind, result.level, result.process_code, result.step_order) == ("incident", 0, "SAL-02", 2)
    assert result.duplicate_of_hint == "", "a hint that names no open ticket is dropped"
    assert "SAL-02 | Wholesale | sales | confirm / down payment" in provider.shown()["question"]


async def test_reception_reads_a_change_back_and_says_whether_the_plan_needs_approval(tmp_path: Path) -> None:
    keys = SealedKeys(tmp_path)
    answer = {
        "summary": "Wholesale customers will pay at 30 days.",
        "affects_count": 188,
        "process_code": "X",
        "kinds_touched": ["payment_term", "tax"],
        "steps_estimate": 3,
    }
    provider = Provider(answer)

    result = await Understanding(keys.sealing, provider.transport).run(UnderstandArgs(ticket("change"), keys.account()))

    assert (result.affects_count, result.process_code, result.needs_plan_approval) == (188, "SAL-02", True)


async def test_the_cartographer_keeps_only_cases_the_bridge_can_run(tmp_path: Path) -> None:
    keys = SealedKeys(tmp_path)
    good = {
        "name": "Counter cash sale",
        "interpretation": [
            {"kind": "create", "document": "sale_order", "values": {}},
            {"kind": "call", "document": "sale_order", "method": "action_confirm"},
            {"kind": "check", "document": "sale_order", "expect": {"state": "sale"}},
        ],
    }
    forbidden = {"name": "Deletes", "interpretation": [{"kind": "call", "document": "sale_order", "method": "unlink"}]}
    unknown = {"name": "Unknown", "interpretation": [{"kind": "create", "document": "spaceship", "values": {}}]}
    provider = Provider({"cases": [good, forbidden, unknown]})

    result = await Casing(keys.sealing, provider.transport).run(CasesArgs(Samples.form(), keys.account(), "es"))

    assert [(case.key, case.name) for case in result.cases] == [("counter-cash-sale", "Counter cash sale")]
    assert "action_confirm" in provider.shown()["system"]
    assert "unlink" not in provider.shown()["system"]
