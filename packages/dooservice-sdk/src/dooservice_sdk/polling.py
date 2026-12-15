"""Asking the same question again until it is answered or the time is up."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import time


class Polling:
    @staticmethod
    async def until(check: Callable[[], Awaitable[bool]], seconds: float, every: float) -> bool:
        """Whether `check` said yes within `seconds`, asked every `every` seconds."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if await check():
                return True
            await asyncio.sleep(every)
        return False
