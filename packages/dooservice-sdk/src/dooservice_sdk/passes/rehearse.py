"""Rehearsing a pass: apply it where it does not matter, then prove it did what it meant to.

Two bridges, one after the other, and the order is the point. The first writes the pass
onto the environment it was given — a clone of the day, made and thrown away by whoever
asked for the rehearsal — and commits each operation, because what is being proved is
that these operations work against this data. The second runs the script inside a
transaction that is rolled back, so proving it leaves nothing of its own behind.
"""

from __future__ import annotations

import msgspec

from ..bridge import BridgeMode
from ..configuration.scripts import ScriptReport, ScriptRunner
from .replay import Replay, ReplayReport


class RehearsalReport(msgspec.Struct):
    environment_id: str
    applied: ReplayReport
    tested: ScriptReport | None = None

    @property
    def ok(self) -> bool:
        return self.applied.ok and (self.tested is None or self.tested.passed)


class Rehearsal:
    def __init__(self, configuration) -> None:
        self.configuration = configuration

    async def on(self, environment_id: str, operations: list[dict], script: dict | None = None) -> RehearsalReport:
        applied = await self.apply(environment_id, operations)
        if not applied.ok or not script:
            return RehearsalReport(environment_id=environment_id, applied=applied)
        tested = await self.test(environment_id, script)
        return RehearsalReport(environment_id=environment_id, applied=applied, tested=tested)

    async def apply(self, environment_id: str, operations: list[dict]) -> ReplayReport:
        bridge = await self.configuration.opened(environment_id, BridgeMode.APPLY)
        try:
            return await Replay(bridge).carry_out(operations)
        finally:
            await bridge.close()

    async def test(self, environment_id: str, script: dict) -> ScriptReport:
        bridge = await self.configuration.opened(environment_id, BridgeMode.TEST)
        try:
            return await ScriptRunner(bridge).run(script)
        finally:
            await bridge.close()
