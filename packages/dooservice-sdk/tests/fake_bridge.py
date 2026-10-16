"""A bridge for the tests: answers by verb and model, keeps every call, never starts a container."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from dooservice_sdk.errors import BridgeVerbFailedError


class FakeBridge:
    def __init__(self, answers: dict[str, Any] | None = None) -> None:
        self.answers: dict[str, Any] = answers or {}
        self.calls: list[tuple[str, dict]] = []
        self.failures: dict[str, tuple[str, str]] = {}
        self.ids = 0

    def fail(self, verb: str, kind: str, message: str = "") -> None:
        self.failures[verb] = (kind, message)

    async def call(self, verb: str, **args: Any) -> Any:
        self.calls.append((verb, args))
        if verb in self.failures:
            kind, message = self.failures[verb]
            raise BridgeVerbFailedError(verb, kind, message)
        answer = self.answers.get(f"{verb}:{args.get('model', '')}", self.answers.get(verb))
        if isinstance(answer, Callable):
            return answer(args)
        if answer is not None:
            return answer
        self.ids += 1
        return {"id": self.ids, "ok": True, "rows": [], "total": 0, "found": True, "values": {}, "after": {}}

    def asked(self, verb: str) -> list[dict]:
        return [args for called, args in self.calls if called == verb]


class FakeBridges:
    """Opens the same fake bridge for every environment, and remembers which modes were asked."""

    def __init__(self, bridge: FakeBridge | None = None) -> None:
        self.bridge = bridge or FakeBridge()
        self.opened: list[tuple[str, str]] = []

    @asynccontextmanager
    async def open(self, environment, project_name: str, mode, database: str = "") -> AsyncIterator[FakeBridge]:
        self.opened.append((str(mode), database or environment.config.pg_db_name))
        yield self.bridge
