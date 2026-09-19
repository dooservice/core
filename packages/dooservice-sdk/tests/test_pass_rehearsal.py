"""Rehearsing a pass, and finding out what a photograph did not see.

Two things are pinned here. A rehearsal stops at the first operation that does not work,
because a half-applied plan that carries on is worse than one that says where it stopped.
And a sweep reports what changed outside the catalogue, because a pass that quietly left
it out would work on the clone and surprise somebody in production.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass
import json
import re

from dooservice_sdk.configuration.catalog import ConfigCatalog
from dooservice_sdk.configuration.sweep import ConfigSweep
from dooservice_sdk.errors import BridgeVerbFailedError
from dooservice_sdk.passes.rehearse import Rehearsal
from dooservice_sdk.passes.replay import Replay

OPERATIONS = [
    {"operation": "create", "model": "account.journal", "key": {"code": "PTTY"},
     "values": {"name": "Petty cash", "type": "cash"}, "order": 120},
    {"operation": "install_modules", "model": "ir.module.module", "values": {"names": ["account"]}, "order": 0},
    {"operation": "update", "model": "res.company", "key": {"xml_id": "base.main_company"},
     "values": {"phone": "+51 1 555 0000"}, "order": 10},
]


class FakeBridge:
    def __init__(self, fails: str = "", mode: str = "apply") -> None:
        self.fails = fails
        self.mode = mode
        self.calls: list[dict] = []
        self.closed = False

    async def call(self, verb: str, **args):
        self.calls.append({"verb": verb, **args})
        if verb == self.fails:
            raise BridgeVerbFailedError(verb, "ambiguous", "two records answer to that name")
        if verb == "write":
            return {"id": 1, "before": {"phone": False}, "after": {"phone": "+51 1 555 0000"}}
        return {"id": 7, "xml_id": "", "after": {}}

    @asynccontextmanager
    async def script(self):
        yield self

    async def close(self) -> None:
        self.closed = True


class FakeConfiguration:
    def __init__(self, bridges: dict) -> None:
        self.bridges = bridges
        self.asked: list[str] = []

    async def opened(self, environment_id: str, mode):
        self.asked.append(str(mode))
        return self.bridges[str(mode)]


async def test_modules_are_installed_before_anything_that_may_need_them() -> None:
    bridge = FakeBridge()

    report = await Replay(bridge).carry_out(OPERATIONS)

    assert report.ok is True
    assert [call["verb"] for call in bridge.calls] == ["install_modules", "write", "create"]
    assert [step.position for step in report.steps] == [1, 2, 3]


async def test_a_write_reports_what_the_field_held_before_and_after() -> None:
    bridge = FakeBridge()

    report = await Replay(bridge).carry_out([OPERATIONS[2]])

    assert report.steps[0].before == {"phone": False}
    assert report.steps[0].after == {"phone": "+51 1 555 0000"}


async def test_a_rehearsal_stops_where_it_broke_and_says_so() -> None:
    """A half-applied plan that carries on is worse than one that stops."""
    bridge = FakeBridge(fails="create")

    report = await Replay(bridge).carry_out(OPERATIONS)

    assert report.ok is False
    assert report.stopped_at == 3
    assert "two records answer" in report.detail
    assert len(report.steps) == 3


async def test_an_operation_nobody_defined_is_refused_rather_than_guessed() -> None:
    bridge = FakeBridge()

    report = await Replay(bridge).carry_out([{"operation": "delete", "model": "res.partner", "order": 1}])

    assert report.ok is False
    assert "not an operation of a pass" in report.detail


async def test_applying_and_testing_use_two_bridges_in_that_order() -> None:
    """The first writes the pass and commits; the second proves it and rolls back."""
    applied = FakeBridge()
    tested = FakeBridge(mode="test")
    configuration = FakeConfiguration({"apply": applied, "test": tested})

    report = await Rehearsal(configuration).on("clone-1", OPERATIONS, {"name": "check", "steps": []})

    assert configuration.asked == ["apply", "test"]
    assert report.ok is True
    assert applied.closed is True
    assert tested.closed is True


async def test_a_pass_that_did_not_apply_is_not_tested_at_all() -> None:
    applied = FakeBridge(fails="install_modules")
    configuration = FakeConfiguration({"apply": applied})

    report = await Rehearsal(configuration).on("clone-1", OPERATIONS, {"name": "check", "steps": []})

    assert configuration.asked == ["apply"]
    assert report.ok is False


@dataclass
class Result:
    exit_code: int
    output: str


class FakePostgres:
    def __init__(self, tables: list[str], counts: dict) -> None:
        self.tables = tables
        self.counts = counts

    async def run_command(self, container: str, command: list[str]):
        sql = command[-1]
        if "information_schema.columns" in sql:
            return Result(0, json.dumps([{"name": table} for table in self.tables]))
        table = re.search(r"FROM (\w+) WHERE write_date", sql).group(1)
        return Result(0, json.dumps([{"changed": self.counts.get(table, 0)}]))


async def test_the_sweep_separates_what_can_be_repeated_from_what_cannot() -> None:
    """A view somebody inherited is exactly what a pass would have left out in silence."""
    postgres = FakePostgres(
        ["account_tax", "ir_ui_view", "base_automation", "res_partner"],
        {"account_tax": 2, "ir_ui_view": 1, "base_automation": 3, "res_partner": 0},
    )
    sweep = ConfigSweep(postgres, ConfigCatalog.for_version("19.0"))

    report = await sweep.since("acme", "2026-09-19T10:00:00")

    assert [change.model for change in report.captured] == ["account.tax"]
    assert {change.model for change in report.uncaptured} == {"ir.ui.view", "base.automation"}
    assert report.complete is False


async def test_a_session_that_touched_nothing_outside_the_catalogue_is_complete() -> None:
    postgres = FakePostgres(["account_tax", "ir_ui_view"], {"account_tax": 2, "ir_ui_view": 0})
    sweep = ConfigSweep(postgres, ConfigCatalog.for_version("19.0"))

    report = await sweep.since("acme", "2026-09-19T10:00:00")

    assert report.complete is True
    assert report.captured[0].changed == 2
