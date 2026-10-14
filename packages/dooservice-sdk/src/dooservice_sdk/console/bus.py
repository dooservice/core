"""What a console needs from NATS: listen on its subjects and publish what the terminal says.

Naming only this much lets a test hand a console a bus that delivers to its own
subscribers, checked against the same shape as the real client.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Protocol

from nats.aio.msg import Msg

MessageHandler = Callable[[Msg], Awaitable[None]]


class Subscription(Protocol):
    async def unsubscribe(self) -> None: ...


class ConsoleBus(Protocol):
    async def subscribe(self, subject: str, *, cb: MessageHandler) -> Subscription: ...

    async def publish(self, subject: str, payload: bytes) -> None: ...
