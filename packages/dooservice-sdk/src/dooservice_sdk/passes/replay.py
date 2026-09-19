"""Carrying out the operations of a pass, one at a time, and saying what each one did.

Every operation reaches its record by a natural key rather than by an id, because the id
a capture saw is not the id the other database has. Modules go first: the rest of the
plan may depend on tables that do not exist yet.

Nothing here decides anything. What to do was decided when the pass was captured and
again when somebody signed it; this repeats it and reports, and stops at the first step
that does not work rather than carrying on into a half-applied plan.
"""

from __future__ import annotations

import msgspec

from ..errors import BridgeVerbFailedError

INSTALL_MODULES = "install_modules"
CREATE = "create"
UPDATE = "update"
ARCHIVE = "archive"
RESTORE = "restore"


class StepOutcome(msgspec.Struct):
    """What happened to one operation, in the words a review screen shows."""

    position: int
    operation: str
    model: str
    ok: bool
    key: dict = msgspec.field(default_factory=dict)
    before: dict = msgspec.field(default_factory=dict)
    after: dict = msgspec.field(default_factory=dict)
    detail: str = ""


class ReplayReport(msgspec.Struct):
    ok: bool = True
    steps: list[StepOutcome] = msgspec.field(default_factory=list)
    stopped_at: int = 0
    detail: str = ""


class Replay:
    def __init__(self, bridge) -> None:
        self.bridge = bridge

    async def carry_out(self, operations: list[dict]) -> ReplayReport:
        report = ReplayReport()
        for position, operation in enumerate(self.ordered(operations), start=1):
            outcome = await self.step(position, operation)
            report.steps.append(outcome)
            if not outcome.ok:
                report.ok = False
                report.stopped_at = position
                report.detail = outcome.detail
                return report
        return report

    @staticmethod
    def ordered(operations: list[dict]) -> list[dict]:
        return sorted(operations, key=lambda operation: operation.get("order", 0))

    async def step(self, position: int, operation: dict) -> StepOutcome:
        kind = operation.get("operation", "")
        model = operation.get("model", "")
        key = operation.get("key") or {}
        try:
            answer = await self.run(kind, model, key, operation.get("values") or {})
        except BridgeVerbFailedError as error:
            return StepOutcome(position=position, operation=kind, model=model, ok=False, key=key, detail=str(error))
        return StepOutcome(
            position=position,
            operation=kind,
            model=model,
            ok=True,
            key=key,
            before=answer.get("before", {}),
            after=answer.get("after", {}),
            detail=str(answer.get("id", "")),
        )

    async def run(self, kind: str, model: str, key: dict, values: dict) -> dict:
        match kind:
            case "install_modules":
                return await self.bridge.call("install_modules", names=values.get("names", []))
            case "create":
                return await self.bridge.call("create", model=model, values={**key, **values})
            case "update":
                return await self.bridge.call("write", model=model, key=key, values=values)
            case "archive":
                return await self.bridge.call("archive", model=model, key=key)
            case "restore":
                return await self.bridge.call("restore", model=model, key=key)
            case _:
                raise BridgeVerbFailedError(kind, "unknown_operation", f"{kind} is not an operation of a pass")
