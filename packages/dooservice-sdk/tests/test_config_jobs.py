"""The three jobs an orchestrator can ask for, and what they are allowed to answer.

The handlers are thin on purpose, so the only thing worth asserting is the shape of what
crosses the wire: identifiers, digests, counts and operations described in business words,
and not one row of the customer's database.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from dooservice_sdk.configuration import ConfigDiff, ConfigOperation, ScriptReport, SnapshotRecord, StepReport
from dooservice_sdk.jobs.context import JobContext
from dooservice_sdk.jobs.dispatcher import WorkflowDispatcher
from dooservice_sdk.jobs.errors import UnknownJobKindError
from dooservice_sdk.jobs.registry import JOBS

ENVIRONMENT = "3f2b1a90-0000-0000-0000-000000000001"


class FakeConfiguration:
    def __init__(self) -> None:
        self.asked: list[dict] = []

    async def take(self, environment_id: str, purpose: str = "") -> SnapshotRecord:
        self.asked.append({"take": environment_id, "purpose": purpose})
        return SnapshotRecord(
            id="20260919120000000000-abcd1234",
            environment_id=environment_id,
            digest="deadbeef",
            taken_at=datetime.now(UTC),
            odoo_version="19.0",
            record_count=432,
            model_count=17,
            missing=["stock.warehouse"],
            purpose=purpose,
        )

    def difference(self, before, after) -> ConfigDiff:
        self.asked.append({"difference": before.environment_id, "before": before, "after": after})
        return ConfigDiff(
            operations=[
                ConfigOperation(
                    operation="create",
                    model="account.journal",
                    key={"code": "PTTY"},
                    values={"name": "Petty cash"},
                    order=120,
                    label="Journals",
                )
            ],
            risk="high",
        )

    async def check(self, environment_id: str, script: dict) -> ScriptReport:
        self.asked.append({"check": environment_id, "script": script})
        return ScriptReport(
            name=script.get("name", ""),
            passed=True,
            steps=[StepReport(position=1, kind="expect", detail="sale.order.amount_total", ok=True, actual=920.0)],
        )


class FakeSDK:
    def __init__(self) -> None:
        self.configuration = FakeConfiguration()


async def nothing(_: str, __: int) -> None:
    return None


def context(args: dict) -> tuple[JobContext, FakeSDK]:
    sdk = FakeSDK()
    return JobContext(args=args, sdk=sdk, progress=nothing), sdk


async def test_a_snapshot_answers_with_its_name_and_its_size_and_nothing_else() -> None:
    ctx, sdk = context({"environment_id": ENVIRONMENT, "purpose": "session opened"})

    answer = await JOBS["config.snapshot"]().run(ctx)

    assert answer["id"] == "20260919120000000000-abcd1234"
    assert answer["digest"] == "deadbeef"
    assert answer["record_count"] == 432
    assert answer["missing"] == ["stock.warehouse"]
    assert "models" not in answer
    assert sdk.configuration.asked[0]["purpose"] == "session opened"


async def test_a_diff_answers_with_operations_a_person_can_read() -> None:
    ctx, sdk = context(
        {
            "before": {"environment_id": ENVIRONMENT, "snapshot_id": "one"},
            "after": {"environment_id": "other", "snapshot_id": "two"},
        }
    )

    answer = await JOBS["config.diff"]().run(ctx)

    assert answer["risk"] == "high"
    assert answer["operations"][0]["model"] == "account.journal"
    assert answer["operations"][0]["key"] == {"code": "PTTY"}
    assert sdk.configuration.asked[0]["before"].snapshot_id == "one"
    assert sdk.configuration.asked[0]["after"].environment_id == "other"


async def test_a_test_run_answers_with_the_report_step_by_step() -> None:
    ctx, sdk = context({"environment_id": ENVIRONMENT, "script": {"name": "Wholesale price", "steps": []}})

    answer = await JOBS["tests.run"]().run(ctx)

    assert answer["passed"] is True
    assert answer["steps"][0]["detail"] == "sale.order.amount_total"
    assert sdk.configuration.asked[0]["script"]["name"] == "Wholesale price"


async def test_the_dispatcher_knows_the_three_kinds_by_name() -> None:
    """What the orchestrator sends is a string. This is the test that the string reaches
    the handler without anything in between having to be told about it."""
    sdk = FakeSDK()
    dispatcher = WorkflowDispatcher(sdk)

    taken = await dispatcher.handle_sync("config.snapshot", {"environment_id": ENVIRONMENT})
    compared = await dispatcher.handle_sync(
        "config.diff",
        {
            "before": {"environment_id": ENVIRONMENT, "snapshot_id": "a"},
            "after": {"environment_id": ENVIRONMENT, "snapshot_id": "b"},
        },
    )
    checked = await dispatcher.handle_sync("tests.run", {"environment_id": ENVIRONMENT, "script": {"steps": []}})

    assert taken["digest"] == "deadbeef"
    assert compared["operations"][0]["operation"] == "create"
    assert checked["passed"] is True


async def test_a_kind_nobody_implements_is_refused_rather_than_ignored() -> None:
    with pytest.raises(UnknownJobKindError):
        await WorkflowDispatcher(FakeSDK()).handle_sync("config.guess", {})
