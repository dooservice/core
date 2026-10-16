"""The cases of a process run through a bridge in test mode, each in a transaction rolled back.

A case creates its own records and reaches them by document kind: the last record created
of that kind. A bridge refusal by name — not found, ambiguous, a method it may not call —
means the case was interpreted wrong; a check that does not hold, or Odoo refusing the
operation, means the result is not what the company expects; anything else broke the run.
"""

from __future__ import annotations

import time

from dooservice_protocol import CaseRun, CaseStep, CaseStepKind, ProcessCase, RunCause

from ..errors import BridgeError, BridgeVerbFailedError
from .bridges import BridgeCalls
from .constants import INTERPRETATION_FAILURES
from .targets import TargetModels


class CaseRunner:
    def __init__(self, session: BridgeCalls) -> None:
        self.session = session
        self.records: dict[str, int] = {}

    def record_of(self, step: CaseStep) -> int:
        record_id = self.records.get(step.document, 0)
        if not record_id:
            raise BridgeVerbFailedError(step.kind, "not_found", f"no {step.document} was created before this step")
        return record_id

    async def step(self, step: CaseStep) -> None:
        model = TargetModels.model_of(step.document)
        match step.kind:
            case CaseStepKind.CREATE:
                created = await self.session.call("create", model=model, values=TargetModels.values(step.values))
                self.records[step.document] = int(created["id"])
            case CaseStepKind.CALL:
                await self.session.call("call", model=model, method=step.method, record_id=self.record_of(step))
            case CaseStepKind.SET_VALUE:
                values = TargetModels.values(step.values)
                await self.session.call("write", model=model, record_id=self.record_of(step), values=values)
            case CaseStepKind.CHECK:
                await self.check(step, model)
            case _:
                raise BridgeVerbFailedError(step.kind, "bad_arguments", f"{step.kind} is not a case step")

    async def check(self, step: CaseStep, model: str) -> None:
        record_id = self.record_of(step)
        for field, wanted in step.expect.items():
            answer = await self.session.call("expect", model=model, field=field, record_id=record_id, equals=wanted)
            if not answer.get("ok"):
                raise BridgeVerbFailedError(
                    "expect", "odoo_error", f"{field} was {answer.get('actual')!r}, not {wanted!r}"
                )

    @staticmethod
    def cause_of(error: BridgeVerbFailedError) -> str:
        return RunCause.INTERPRETATION if error.kind in INTERPRETATION_FAILURES else RunCause.RESULT

    async def run_case(self, case: ProcessCase) -> CaseRun:
        started = time.monotonic()
        self.records = {}
        await self.session.call("test_begin")
        try:
            for order, step in enumerate(case.interpretation, start=1):
                try:
                    await self.step(step)
                except BridgeVerbFailedError as error:
                    detail = f"step {order} ({step.kind} {step.document}): {error}"
                    return CaseRun(
                        case.key, False, self.cause_of(error), order, detail, round(time.monotonic() - started, 1)
                    )
            return CaseRun(case.key, True, RunCause.PASSED, 0, "", round(time.monotonic() - started, 1))
        except BridgeError as error:
            return CaseRun(case.key, False, RunCause.ERROR, 0, str(error), round(time.monotonic() - started, 1))
        finally:
            await self.session.call("test_end")

    async def run(self, cases: list[ProcessCase]) -> list[CaseRun]:
        return [await self.run_case(case) for case in cases]
