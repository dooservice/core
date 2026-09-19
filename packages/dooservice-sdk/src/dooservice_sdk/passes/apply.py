"""Carrying a pass into production, and undoing it when production disagrees.

The rehearsal proved these operations work against a copy of this data. What is left to
prove is that production is still the database the copy was made from, and that is not a
matter of trust: before anything is written, every record the pass is about to touch is
read and compared against what the capture saw. A value that moved in between is somebody
else's work, and the pass stops rather than stepping on it.

Then the operations are repeated in order, the script is run, and what production ended up
doing is compared with what the rehearsal did. Any of those three going wrong walks the
successful steps back in reverse — the previous values are known, because every write
reported them — and the backup taken beforehand is what remains when even that cannot be
done.
"""

from __future__ import annotations

import msgspec

from ..bridge import BridgeMode
from ..configuration.scripts import ScriptReport, ScriptRunner
from ..errors import BridgeVerbFailedError
from .replay import UPDATE, Replay, ReplayReport, StepOutcome


class Drift(msgspec.Struct):
    """A record that is not what the pass was captured against."""

    model: str
    key: dict
    field: str
    expected: object = None
    found: object = None
    reason: str = "changed"


class Divergence(msgspec.Struct):
    """A step that did something here other than what it did in the rehearsal."""

    position: int
    model: str
    field: str
    rehearsed: object = None
    applied: object = None


class ApplyReport(msgspec.Struct):
    environment_id: str
    ok: bool = False
    stage: str = "drift"
    backup_id: str = ""
    drift: list[Drift] = msgspec.field(default_factory=list)
    applied: ReplayReport | None = None
    tested: ScriptReport | None = None
    divergence: list[Divergence] = msgspec.field(default_factory=list)
    rolled_back: ReplayReport | None = None
    detail: str = ""


class Application:
    def __init__(self, configuration) -> None:
        self.configuration = configuration

    async def on(
        self,
        environment_id: str,
        operations: list[dict],
        script: dict | None = None,
        rehearsal: dict | None = None,
        backup_id: str = "",
        force: bool = False,
    ) -> ApplyReport:
        report = ApplyReport(environment_id=environment_id, backup_id=backup_id)
        bridge = await self.configuration.opened(environment_id, BridgeMode.APPLY)
        try:
            report.drift = await self.drift(bridge, operations)
            if report.drift and not force:
                report.detail = "production moved since this pass was captured"
                return report
            report.stage = "applying"
            report.applied = await Replay(bridge).carry_out(operations)
            if not report.applied.ok:
                return await self.undo(bridge, report, report.applied.detail)
            report.divergence = self.compare(report.applied, rehearsal or {})
            if report.divergence:
                report.stage = "comparing"
                return await self.undo(bridge, report, "production did not do what the rehearsal did")
        finally:
            await bridge.close()
        if script:
            report.stage = "testing"
            report.tested = await self.test(environment_id, script)
            if not report.tested.passed:
                return await self.undo_apart(environment_id, report, "the script did not pass in production")
        report.stage = "done"
        report.ok = True
        return report

    async def drift(self, bridge, operations: list[dict]) -> list[Drift]:
        """What the pass is about to touch, read before it is touched.

        Only the fields the pass writes are compared. A record that changed in a field
        this pass never mentions is not in the way, and reporting it would teach the
        reader to ignore the warning that matters.
        """
        found: list[Drift] = []
        for operation in operations:
            kind = operation.get("operation", "")
            if kind not in (UPDATE, "archive"):
                continue
            model, key = operation.get("model", ""), operation.get("key") or {}
            expected = operation.get("before") or {}
            try:
                answer = await bridge.call("peek", model=model, key=key, fields=sorted(expected))
            except BridgeVerbFailedError as error:
                found.append(Drift(model=model, key=key, field="", reason=str(error)))
                continue
            if not answer.get("found"):
                found.append(Drift(model=model, key=key, field="", reason=answer.get("reason", "not_found")))
                continue
            held = answer.get("values") or {}
            for field, was in expected.items():
                if field in held and held[field] != was:
                    found.append(Drift(model=model, key=key, field=field, expected=was, found=held[field]))
        return found

    @staticmethod
    def compare(applied: ReplayReport, rehearsal: dict) -> list[Divergence]:
        """What production ended up holding, against what the clone ended up holding.

        The fields are the ones the pass wrote, so this catches the case the drift check
        cannot: a default, an automation or a constraint that behaves differently here
        and leaves the record in a state nobody rehearsed.
        """
        rehearsed = {step.get("position"): step for step in (rehearsal.get("applied") or {}).get("steps", [])}
        divergence: list[Divergence] = []
        for step in applied.steps:
            mirror = rehearsed.get(step.position)
            if not mirror:
                continue
            there = mirror.get("after") or {}
            for field, value in (step.after or {}).items():
                if field in there and there[field] != value:
                    divergence.append(
                        Divergence(
                            position=step.position, model=step.model, field=field, rehearsed=there[field], applied=value
                        )
                    )
        return divergence

    async def test(self, environment_id: str, script: dict) -> ScriptReport:
        bridge = await self.configuration.opened(environment_id, BridgeMode.TEST)
        try:
            return await ScriptRunner(bridge).run(script)
        finally:
            await bridge.close()

    async def undo_apart(self, environment_id: str, report: ApplyReport, detail: str) -> ApplyReport:
        bridge = await self.configuration.opened(environment_id, BridgeMode.APPLY)
        try:
            return await self.undo(bridge, report, detail)
        finally:
            await bridge.close()

    async def undo(self, bridge, report: ApplyReport, detail: str) -> ApplyReport:
        """Every step that worked, walked back in the order it was done, last one first."""
        report.detail = detail
        steps = [step for step in (report.applied.steps if report.applied else []) if step.ok]
        report.rolled_back = await Replay(bridge).carry_out(self.inverse(steps))
        return report

    @staticmethod
    def inverse(steps: list[StepOutcome]) -> list[dict]:
        undoing: list[dict] = []
        for order, step in enumerate(reversed(steps)):
            match step.operation:
                case "create":
                    undoing.append({"order": order, "operation": "archive", "model": step.model, "key": step.key})
                case "update":
                    undoing.append(
                        {
                            "order": order,
                            "operation": UPDATE,
                            "model": step.model,
                            "key": step.key,
                            "values": step.before,
                        }
                    )
                case "archive":
                    undoing.append({"order": order, "operation": "restore", "model": step.model, "key": step.key})
                case _:
                    continue
        return undoing
