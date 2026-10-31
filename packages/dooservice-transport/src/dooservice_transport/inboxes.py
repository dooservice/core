"""What an agent needs from NATS to listen: a subject, and a callback for what arrives on it.

Naming only this much lets a test hand the agent a connection that records what it
subscribed to, checked against the same shape as the real client.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Protocol

from nats.aio.msg import Msg
from nats.js.api import ConsumerConfig

MessageHandler = Callable[[Msg], Awaitable[None]]


class Subscriber(Protocol):
    async def subscribe(self, subject: str, *, cb: MessageHandler) -> object: ...


class DurableSubscriber(Protocol):
    async def subscribe(
        self, subject: str, *, durable: str, cb: MessageHandler, config: ConsumerConfig | None = None
    ) -> object: ...
