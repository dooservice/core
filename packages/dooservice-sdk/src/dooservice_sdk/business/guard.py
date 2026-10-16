"""Production compared with what the rehearsal saw, before anything is applied to it.

A record that moved since the rehearsal is somebody else's work, and stepping on it
silently is the one thing this path exists to prevent. Every expectation is peeked by
kind and name; a mismatch is a sentence a consultant can read, and nothing is applied.
"""

from __future__ import annotations

from dooservice_protocol import ExpectedConfig

from .bridges import BridgeCalls
from .targets import TargetModels


class PeekedValues:
    """What the bridge read, made comparable with what the rehearsal recorded: a link is its name."""

    @staticmethod
    def plain(value: object) -> object:
        if isinstance(value, list) and len(value) == 2 and isinstance(value[0], int):
            return value[1]
        if isinstance(value, list):
            return len(value)
        return value

    @classmethod
    def differences(cls, wanted: dict, found: dict) -> list[str]:
        return [
            f"{field} is {cls.plain(found.get(field))!r}, the rehearsal saw {value!r}"
            for field, value in wanted.items()
            if cls.plain(found.get(field)) != value
        ]


class ProductionGuard:
    def __init__(self, session: BridgeCalls) -> None:
        self.session = session

    async def check_one(self, expected: ExpectedConfig) -> list[str]:
        peeked = await self.session.call(
            "peek",
            model=TargetModels.model_of(expected.kind),
            key=TargetModels.key_of(expected.name),
            fields=list(expected.values),
        )
        found = bool(peeked.get("found"))
        if found != expected.exists:
            state = "exists now" if found else "is no longer there"
            return [f"{expected.kind} «{expected.name}» {state}"]
        if not found:
            return []
        mismatched = PeekedValues.differences(expected.values, peeked.get("values") or {})
        return [f"{expected.kind} «{expected.name}»: {detail}" for detail in mismatched]

    async def check(self, expectations: list[ExpectedConfig]) -> list[str]:
        mismatches: list[str] = []
        for expected in expectations:
            mismatches += await self.check_one(expected)
        return mismatches
