"""An agent waits for its job queue while a connection that ended still holds it, and gives
up only on anything else, or after a while."""

from __future__ import annotations

from dooservice_transport.inboxes import MessageHandler
from dooservice_transport.job_queue import JobQueue
from nats.js.api import ConsumerConfig
import nats.js.errors
import pytest


class HeldQueue:
    def __init__(self, refusals: int, message: str = "consumer is already bound to a subscription") -> None:
        self.refusals = refusals
        self.message = message
        self.asked = 0

    async def subscribe(
        self, subject: str, *, durable: str, cb: MessageHandler, config: ConsumerConfig | None = None
    ) -> object:
        self.asked += 1
        if self.asked <= self.refusals:
            raise nats.js.errors.Error(self.message)
        return durable

    @staticmethod
    async def cb(message: object) -> None:
        return None


class TestJobQueue:
    async def test_it_waits_until_the_old_connection_lets_go(self) -> None:
        queue = HeldQueue(refusals=2)

        bound = await JobQueue(queue, wait_seconds=1, every_seconds=0).bind("jobs.agent.a", "agent-a", HeldQueue.cb)

        assert (bound, queue.asked) == ("agent-a", 3)

    async def test_any_other_refusal_is_not_waited_on(self) -> None:
        with pytest.raises(nats.js.errors.Error):
            await JobQueue(HeldQueue(refusals=1, message="stream not found"), every_seconds=0).bind(
                "jobs.agent.a", "agent-a", HeldQueue.cb
            )

    async def test_it_gives_up_after_a_while(self) -> None:
        with pytest.raises(nats.js.errors.Error):
            await JobQueue(HeldQueue(refusals=100), wait_seconds=0.02, every_seconds=0.01).bind(
                "jobs.agent.a", "agent-a", HeldQueue.cb
            )
