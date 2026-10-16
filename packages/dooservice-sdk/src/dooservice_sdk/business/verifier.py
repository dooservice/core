"""What was applied, read back: each step's target is as the step says, or the step is named."""

from __future__ import annotations

from dooservice_protocol import ConfigAction, ConfigStep

from .bridges import BridgeCalls
from .guard import PeekedValues
from .targets import TargetModels


class Verification:
    def __init__(self, verified: bool, failed_step: int | None = None, detail: str = "") -> None:
        self.verified = verified
        self.failed_step = failed_step
        self.detail = detail


class Verifier:
    def __init__(self, session: BridgeCalls) -> None:
        self.session = session

    @staticmethod
    def wanted(step: ConfigStep) -> dict:
        """The plain values a step wrote; a reference is checked by the name it points at."""
        return {
            field: value["name"] if isinstance(value, dict) else value
            for field, value in step.values.items()
            if not isinstance(value, dict) or "name" in value
        }

    async def peek(self, step: ConfigStep, fields: list[str]) -> dict:
        return await self.session.call(
            "peek", model=TargetModels.model_of(step.kind), key=TargetModels.key_of(step.target_name), fields=fields
        )

    async def check(self, step: ConfigStep) -> str:
        """Nothing when the step holds; otherwise what does not."""
        if step.scope is not None:
            return ""
        wanted = self.wanted(step)
        peeked = await self.peek(step, list(wanted))
        if not peeked.get("found"):
            return f"{step.kind} «{step.target_name}» is not there"
        values = peeked.get("values") or {}
        match step.action:
            case ConfigAction.ARCHIVE if values.get("active", False):
                return f"{step.kind} «{step.target_name}» is still active"
            case ConfigAction.RESTORE if not values.get("active", True):
                return f"{step.kind} «{step.target_name}» is still archived"
            case ConfigAction.CREATE | ConfigAction.SET_VALUE:
                return "; ".join(PeekedValues.differences(wanted, values))
        return ""

    async def verify(self, steps: list[ConfigStep]) -> Verification:
        for step in steps:
            detail = await self.check(step)
            if detail:
                return Verification(False, step.order, detail)
        return Verification(True)
