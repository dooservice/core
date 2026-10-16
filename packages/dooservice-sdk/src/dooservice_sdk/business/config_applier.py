"""Configuration steps applied through a bridge: on the test copy to rehearse, on production once approved.

Every target is reached by kind and name; a step the planner left blocked, or one the bridge
refuses, stops the plan and says which step. A step with a scope writes to every document
of the set, page by page, because the bridge hands out at most a page of rows at a time.
"""

from __future__ import annotations

from dooservice_models import BRIDGE_MAX_ROWS
from dooservice_protocol import ConfigAction, ConfigStep

from ..errors import BridgeVerbFailedError
from .bridges import BridgeCalls
from .errors import StepBlockedError
from .targets import TargetModels


class ConfigApplier:
    def __init__(self, session: BridgeCalls) -> None:
        self.session = session

    async def scoped_ids(self, step: ConfigStep) -> list[int]:
        if step.scope is None:
            return []
        field = TargetModels.scope_field(step.kind, step.scope.kind)
        anchor = await self.session.call(
            "resolve_key", model=TargetModels.model_of(step.scope.kind), key=TargetModels.key_of(step.scope.name)
        )
        model, found, offset = TargetModels.model_of(step.kind), [], 0
        while True:
            page = await self.session.call(
                "search_read",
                model=model,
                domain=[[field, "in", [anchor["id"]]]],
                fields=["id"],
                limit=BRIDGE_MAX_ROWS,
                offset=offset,
            )
            found += [int(row["id"]) for row in page.get("rows") or []]
            offset += BRIDGE_MAX_ROWS
            if not page.get("truncated"):
                return found

    async def step(self, step: ConfigStep) -> int:
        """How many records the step changed."""
        model, key = TargetModels.model_of(step.kind), TargetModels.key_of(step.target_name)
        values = TargetModels.values(step.values)
        match step.action:
            case ConfigAction.CREATE:
                await self.session.call("create", model=model, values={"name": step.target_name, **values})
                return 1
            case ConfigAction.SET_VALUE if step.scope is not None:
                ids = await self.scoped_ids(step)
                for record_id in ids:
                    await self.session.call("write", model=model, record_id=record_id, values=values)
                return len(ids)
            case ConfigAction.SET_VALUE:
                await self.session.call("write", model=model, key=key, values=values)
            case ConfigAction.ARCHIVE:
                await self.session.call("archive", model=model, key=key)
            case ConfigAction.RESTORE:
                await self.session.call("restore", model=model, key=key)
            case _:
                raise StepBlockedError(step.order, f"{step.action} is not an action")
        return 1

    async def apply(self, steps: list[ConfigStep]) -> dict[int, int]:
        """Each step's order and how many records it changed, in the order applied."""
        changed: dict[int, int] = {}
        for step in steps:
            if step.blocked_reason:
                raise StepBlockedError(step.order, step.blocked_reason)
            try:
                changed[step.order] = await self.step(step)
            except BridgeVerbFailedError as error:
                raise StepBlockedError(step.order, str(error)) from error
        return changed
