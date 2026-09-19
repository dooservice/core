"""Carrying a pass into production: what stops it, and what it undoes when it goes wrong.

Four things are pinned here. Production is read before it is written, and a value that
moved since the capture stops the pass without a single write. What production ended up
holding is compared with what the clone held, because a default or an automation that
behaves differently here is exactly what a rehearsal cannot see. A failure anywhere walks
the successful steps back, last one first, using the values the writes themselves
reported. And a step that was never carried out is never undone.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from dooservice_sdk.configuration.scripts import ScriptReport
from dooservice_sdk.errors import BridgeVerbFailedError
from dooservice_sdk.passes.apply import Application

OPERATIONS = [
    {"operation": "update", "model": "res.company", "key": {"xml_id": "base.main_company"},
     "before": {"phone": False}, "values": {"phone": "+51 1 555 0000"}, "order": 10},
    {"operation": "create", "model": "account.journal", "key": {"code": "PTTY"},
     "values": {"name": "Petty cash"}, "order": 120},
]

REHEARSAL = {
    "applied": {
        "ok": True,
        "steps": [
            {"position": 1, "model": "res.company", "operation": "update", "ok": True,
             "after": {"phone": "+51 1 555 0000"}},
            {"position": 2, "model": "account.journal", "operation": "create", "ok": True,
             "after": {"name": "Petty cash"}},
        ],
    }
}


class FakeBridge:
    def __init__(self, held: dict | None = None, fails: str = "", writes: dict | None = None) -> None:
        self.held = held if held is not None else {"phone": False}
        self.fails = fails
        self.writes = writes or {"phone": "+51 1 555 0000"}
        self.calls: list[dict] = []
        self.closed = False

    async def call(self, verb: str, **args):
        self.calls.append({"verb": verb, **args})
        if verb == self.fails:
            raise BridgeVerbFailedError(verb, "ambiguous", "two records answer to that name")
        match verb:
            case "peek":
                return {"found": True, "id": 1, "values": dict(self.held)}
            case "write":
                return {"id": 1, "before": {"phone": False}, "after": dict(self.writes)}
            case _:
                return {"id": 7, "xml_id": "", "after": {"name": "Petty cash"}}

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


def verbs(bridge: FakeBridge) -> list[str]:
    return [call["verb"] for call in bridge.calls]


async def test_a_value_that_moved_since_the_capture_stops_the_pass_before_any_write() -> None:
    """Somebody else's work is not something to step on quietly."""
    bridge = FakeBridge(held={"phone": "+51 1 999 9999"})

    report = await Application(FakeConfiguration({"apply": bridge})).on("prod", OPERATIONS, rehearsal=REHEARSAL)

    assert report.ok is False
    assert report.stage == "drift"
    assert [(drift.field, drift.found) for drift in report.drift] == [("phone", "+51 1 999 9999")]
    assert verbs(bridge) == ["peek"]


async def test_the_record_a_pass_meant_to_change_having_vanished_is_drift_too() -> None:
    class Gone(FakeBridge):
        async def call(self, verb: str, **args):
            self.calls.append({"verb": verb, **args})
            return {"found": False, "reason": "not_found", "values": {}} if verb == "peek" else {"id": 0}

    bridge = Gone()

    report = await Application(FakeConfiguration({"apply": bridge})).on("prod", OPERATIONS)

    assert report.ok is False
    assert report.drift[0].reason == "not_found"


async def test_a_signature_that_knew_about_the_change_may_go_through_anyway() -> None:
    bridge = FakeBridge(held={"phone": "+51 1 999 9999"})

    report = await Application(FakeConfiguration({"apply": bridge})).on(
        "prod", OPERATIONS, rehearsal=REHEARSAL, force=True
    )

    assert report.ok is True
    assert report.drift != []
    assert verbs(bridge) == ["peek", "write", "create"]


async def test_production_doing_something_other_than_the_clone_did_is_undone() -> None:
    """A default or an automation that behaves differently here is what a rehearsal cannot see."""
    bridge = FakeBridge(writes={"phone": "+51 1 555 1111"})

    report = await Application(FakeConfiguration({"apply": bridge})).on("prod", OPERATIONS, rehearsal=REHEARSAL)

    assert report.ok is False
    assert report.stage == "comparing"
    assert [(item.position, item.applied) for item in report.divergence] == [(1, "+51 1 555 1111")]
    assert verbs(bridge) == ["peek", "write", "create", "archive", "write"]
    assert bridge.calls[-1]["values"] == {"phone": False}


async def test_a_step_that_broke_takes_the_ones_before_it_back_with_it() -> None:
    bridge = FakeBridge(fails="create")

    report = await Application(FakeConfiguration({"apply": bridge})).on("prod", OPERATIONS, rehearsal=REHEARSAL)

    assert report.ok is False
    assert report.applied.stopped_at == 2
    assert verbs(bridge) == ["peek", "write", "create", "write"]
    assert report.rolled_back.ok is True


async def test_nothing_is_undone_when_nothing_was_written() -> None:
    class Refusing(FakeBridge):
        async def call(self, verb: str, **args):
            self.calls.append({"verb": verb, **args})
            if verb == "peek":
                return {"found": True, "id": 1, "values": {"phone": False}}
            raise BridgeVerbFailedError(verb, "locked", "the database is read only right now")

    bridge = Refusing()

    report = await Application(FakeConfiguration({"apply": bridge})).on("prod", OPERATIONS, rehearsal=REHEARSAL)

    assert report.ok is False
    assert report.rolled_back.steps == []


async def test_the_script_failing_in_production_undoes_the_pass(monkeypatch) -> None:
    """Applying and proving are two bridges, and the second one's verdict still binds the first."""
    applying = FakeBridge()
    testing = FakeBridge()
    configuration = FakeConfiguration({"apply": applying, "test": testing})

    async def failed(self, environment_id: str, script: dict) -> ScriptReport:
        return ScriptReport(name="check", passed=False)

    monkeypatch.setattr(Application, "test", failed)

    report = await Application(configuration).on("prod", OPERATIONS, {"name": "check"}, REHEARSAL)

    assert report.ok is False
    assert report.stage == "testing"
    assert verbs(applying)[-2:] == ["archive", "write"]


async def test_a_pass_that_matched_the_rehearsal_and_passed_is_done() -> None:
    applying = FakeBridge()
    testing = FakeBridge()
    configuration = FakeConfiguration({"apply": applying, "test": testing})

    report = await Application(configuration).on("prod", OPERATIONS, rehearsal=REHEARSAL, backup_id="b-1")

    assert report.ok is True
    assert report.stage == "done"
    assert report.backup_id == "b-1"
    assert report.rolled_back is None
    assert applying.closed is True
