"""business.run: the copy made or reused, the plan applied to it, the cases run in test mode."""

from __future__ import annotations

from pathlib import Path

from dooservice_models import Environment
from dooservice_protocol import ConfigStep, RunArgs
from dooservice_sdk.business.errors import CopyNotMadeError
from dooservice_sdk.business.rehearsal import CaseRehearsal
from dooservice_sdk.business.test_copy import TestCopy

from .business_checkout import PROJECT, Checkout
from .business_forms import Samples
from .fake_bridge import FakeBridge, FakeBridges


class ScriptedCopy(TestCopy):
    def __init__(self, failing: bool = False) -> None:
        self.failing = failing
        self.ensured: list[bool] = []
        self.forgotten = 0

    async def ensure(self, environment: Environment, refresh: bool = False) -> str:
        if self.failing:
            raise CopyNotMadeError("acme_test", "no room")
        self.ensured.append(refresh)
        return "2026-10-16T11:02:00+00:00"

    def forget(self) -> None:
        self.forgotten += 1


async def test_the_cases_run_on_the_copy_in_test_mode(tmp_path: Path) -> None:
    bridge = FakeBridge({"create": {"id": 1}, "expect": {"ok": True}})
    bridges, copy = FakeBridges(bridge), ScriptedCopy()

    result = await CaseRehearsal(bridges, copy).run(RunArgs("e", Samples.form()), Checkout.make(tmp_path), PROJECT)

    assert bridges.opened == [("test", "acme_test")]
    assert (result.copy_at, result.applied, result.passed, result.failed) == ("2026-10-16T11:02:00+00:00", False, 1, 0)
    assert copy.ensured == [False]
    assert copy.forgotten == 0


async def test_a_plan_is_applied_to_the_copy_first_and_the_copy_is_then_forgotten(tmp_path: Path) -> None:
    bridge = FakeBridge({"create": {"id": 1}, "expect": {"ok": True}})
    bridges, copy = FakeBridges(bridge), ScriptedCopy()
    plan = [ConfigStep(1, "create", "payment_term", "30 days")]
    args = RunArgs("e", Samples.form(), case_keys=["wholesale-down-payment"], config_plan=plan, refresh_copy=True)

    result = await CaseRehearsal(bridges, copy).run(args, Checkout.make(tmp_path), PROJECT)

    assert [mode for mode, _ in bridges.opened] == ["apply", "test"]
    assert result.applied is True
    assert copy.ensured == [True]
    assert copy.forgotten == 1


async def test_a_blocked_plan_or_a_copy_that_cannot_be_made_is_an_error_not_a_run(tmp_path: Path) -> None:
    environment = Checkout.make(tmp_path)
    blocked = [ConfigStep(1, "create", "payment_term", "30 days", blocked_reason="already exists")]

    stopped = await CaseRehearsal(FakeBridges(), ScriptedCopy()).run(
        RunArgs("e", Samples.form(), config_plan=blocked), environment, PROJECT
    )
    no_copy = await CaseRehearsal(FakeBridges(), ScriptedCopy(failing=True)).run(
        RunArgs("e", Samples.form()), environment, PROJECT
    )

    assert stopped.error == "step 1 cannot be applied: already exists"
    assert stopped.cases == []
    assert "acme_test could not be made" in no_copy.error
