"""Every target of a plan found on production by name before the plan is returned.

A step that creates something must find nothing of that name; every other step must find
exactly one record, and so must the set it applies to. Zero or many leaves the step with
a `blocked_reason`, and a plan with a blocked step is never applied. A step without an
inverse gets the obvious one, except a value change, whose inverse only the planner knows.
"""

from __future__ import annotations

from dooservice_protocol import ConfigAction, ConfigStep

from .bridges import BridgeCalls
from .errors import UnknownKindError
from .targets import TargetModels


class InverseFilling:
    @staticmethod
    def complete(step: ConfigStep) -> None:
        if step.inverse is not None or step.blocked_reason:
            return
        match step.action:
            case ConfigAction.CREATE:
                step.inverse = ConfigStep(step.order, ConfigAction.ARCHIVE, step.kind, step.target_name)
            case ConfigAction.ARCHIVE:
                step.inverse = ConfigStep(step.order, ConfigAction.RESTORE, step.kind, step.target_name)
            case ConfigAction.RESTORE:
                step.inverse = ConfigStep(step.order, ConfigAction.ARCHIVE, step.kind, step.target_name)
            case _:
                step.blocked_reason = "no inverse was given for the value change"


class TargetResolution:
    def __init__(self, session: BridgeCalls) -> None:
        self.session = session

    async def matches(self, kind: str, name: str) -> int:
        answer = await self.session.call(
            "search_read",
            model=TargetModels.model_of(kind),
            domain=[["name", "=", name]],
            fields=["id"],
            limit=2,
            context={"active_test": False},
        )
        found: dict = answer or {}
        return int(found.get("total") or len(found.get("rows") or []))

    async def resolve(self, step: ConfigStep) -> None:
        if step.action not in ConfigAction.__members__.values():
            step.blocked_reason = f"{step.action} is not an action"
            return
        try:
            step.matches = await self.matches(step.kind, step.target_name)
            scoped = await self.matches(step.scope.kind, step.scope.name) if step.scope else 1
        except UnknownKindError as error:
            step.blocked_reason = str(error)
            return
        if step.action == ConfigAction.CREATE and step.matches:
            step.blocked_reason = f"a {step.kind} named «{step.target_name}» already exists"
        elif step.action != ConfigAction.CREATE and step.matches != 1 and not step.scope:
            step.blocked_reason = (
                f"{step.matches} {step.kind} records are named «{step.target_name}»; exactly one is needed"
            )
        elif scoped != 1:
            step.blocked_reason = f"{scoped} records match the set «{step.scope.name if step.scope else ''}»"

    async def resolve_all(self, steps: list[ConfigStep]) -> list[ConfigStep]:
        for order, step in enumerate(steps, start=1):
            step.order = order
            await self.resolve(step)
            InverseFilling.complete(step)
        return steps
