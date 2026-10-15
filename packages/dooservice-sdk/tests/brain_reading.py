"""The environment's database as a build reads it in the tests: scripted answers, every query kept."""

from __future__ import annotations

from typing import Any


class ScriptedReading:
    def __init__(self, answers: dict[str, list[str]] | None = None, owned: set[int] | None = None) -> None:
        self.answers = answers or {}
        self.owned_ids = owned or set()
        self.asked: list[str] = []

    @classmethod
    def of(cls, answers: dict[str, list[str]] | None = None, owned: set[int] | None = None) -> Any:
        """One handed to code that expects the real reading."""
        return cls(answers, owned)

    async def values(self, sql: str) -> list[str]:
        self.asked.append(sql)
        return next((answer for part, answer in self.answers.items() if part in sql), [])

    async def owned(self, model: str, ids: list[int]) -> set[int]:
        return {number for number in ids if number in self.owned_ids}

    async def active_mail_servers(self) -> int:
        found = await self.values("ir_mail_server")
        return int(found[0]) if found else 0
