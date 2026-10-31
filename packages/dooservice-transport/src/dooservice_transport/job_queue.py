"""Binding an agent to its job queue, which a connection that just died may still hold.

NATS frees a durable consumer only once it notices its subscriber is gone. An agent that
restarts or is reinstalled before then is told the queue is bound, and exiting on that
only had systemd start it again five seconds later, for as long as it took.

The queue is created by name, so nats-py asks on `$JS.API.CONSUMER.CREATE.<stream>.<name>.<filter>`:
the server refuses a request whose filter is not the one in that subject, which is what
lets an agent's credentials allow creating its own queue over its own subject and nothing
else. Created by durable name only, the request carries the filter in the body alone, and
a grant to create it would have let an agent read another's jobs.
"""

from __future__ import annotations

import asyncio
import logging

from nats.js.api import ConsumerConfig
import nats.js.errors

from .constants import QUEUE_BOUND_RETRY_SECONDS, QUEUE_BOUND_TEXT, QUEUE_BOUND_WAIT_SECONDS
from .inboxes import DurableSubscriber, MessageHandler

log = logging.getLogger(__name__)


class JobQueue:
    def __init__(
        self,
        stream: DurableSubscriber,
        wait_seconds: float = QUEUE_BOUND_WAIT_SECONDS,
        every_seconds: float = QUEUE_BOUND_RETRY_SECONDS,
    ) -> None:
        self.stream = stream
        self.wait_seconds = wait_seconds
        self.every_seconds = every_seconds

    async def bind(self, subject: str, durable: str, cb: MessageHandler) -> object:
        waited = 0.0
        while True:
            try:
                return await self.stream.subscribe(
                    subject, durable=durable, cb=cb, config=ConsumerConfig(name=durable, durable_name=durable)
                )
            except nats.js.errors.Error as refused:
                if QUEUE_BOUND_TEXT not in str(refused) or waited >= self.wait_seconds:
                    raise
            log.info("The job queue %s is still held by a connection that ended; asking again", durable)
            await asyncio.sleep(self.every_seconds)
            waited += self.every_seconds
