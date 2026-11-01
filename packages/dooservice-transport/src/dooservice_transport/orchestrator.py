from __future__ import annotations

import logging
import uuid

import msgspec
import nats
from nats.aio.client import Client as NatsClient
import nats.js
from nats.js.api import DiscardPolicy, RetentionPolicy, StorageType, StreamConfig
from nats.js.errors import Error as JetStreamError, NotFoundError as StreamNotFoundError

from .auth import AuthOptions
from .constants import (
    DUPLICATE_WINDOW_SECONDS,
    JOBS_MAX_AGE_SECONDS,
    JOBS_STREAM,
    RESULT_MAX_MESSAGE_BYTES,
    RESULTS_MAX_AGE_SECONDS,
    RESULTS_MAX_BYTES,
    RESULTS_STREAM,
)
from .errors import AgentError
from .protocol.messages import JobSubmit, QueryRequest, QueryResponse
from .subjects import Subjects

log = logging.getLogger(__name__)


class OrchestratorTransport:
    def __init__(
        self,
        nats_url: str,
        nats_ws_url: str = "",
        creds_path: str = "",
    ) -> None:
        self.nats_url = nats_url
        self.nats_ws_url = nats_ws_url
        self.creds_path = creds_path
        self.nc: NatsClient | None = None
        self.js: nats.js.JetStreamContext | None = None

    async def connect(self) -> None:
        self.nc = await nats.connect(
            self.nats_url,
            max_reconnect_attempts=-1,
            reconnect_time_wait=2,
            **AuthOptions.auth_options(self.creds_path),
        )
        self.js = self.nc.jetstream()
        await self.provision_streams()
        log.info("OrchestratorTransport connected at %s", self.nats_url)

    async def close(self) -> None:
        if self.nc:
            await self.nc.drain()

    async def request_agent(self, agent_id: str, kind: str, args: dict, timeout: int = 30) -> dict:
        assert self.nc is not None
        payload = msgspec.json.encode(QueryRequest(kind=kind, args=args))
        raw = await self.nc.request(Subjects.query_inbox_agent(agent_id), payload, timeout=timeout)
        response = msgspec.json.decode(raw.data, type=QueryResponse)
        if not response.ok:
            raise AgentError(response.error or "unknown agent error", response.code, response.params)
        return response.data or {}

    async def dispatch_to_agent(self, agent_id: str, kind: str, args: dict) -> str:
        """Fire-and-forget async job to one agent, which is the only kind there is:
        work is addressed to the machine its project lives on."""
        assert self.js is not None
        job_id = str(uuid.uuid4())
        await self.js.publish(
            Subjects.job_inbox_agent(agent_id),
            msgspec.json.encode(JobSubmit(job_id=job_id, kind=kind, args=args)),
        )
        return job_id

    async def provision_streams(self) -> None:
        """The two streams, with limits, and the limits applied to streams made before them.

        Without limits RESULTS grew until the account's storage was full, and then no
        agent could report a result. A job left in JOBS for days is one nobody waits for
        any more: a restore or a delete that runs the week after it was asked for is
        worse than one that never ran, so jobs expire after three days. Results are kept
        a week, which is longer than anybody follows one.
        """
        assert self.js is not None
        streams = {
            JOBS_STREAM: StreamConfig(
                name=JOBS_STREAM,
                subjects=["jobs.>"],
                retention=RetentionPolicy.WORK_QUEUE,
                storage=StorageType.FILE,
                max_age=JOBS_MAX_AGE_SECONDS,
                duplicate_window=DUPLICATE_WINDOW_SECONDS,
            ),
            RESULTS_STREAM: StreamConfig(
                name=RESULTS_STREAM,
                subjects=["results.>"],
                retention=RetentionPolicy.LIMITS,
                storage=StorageType.FILE,
                max_age=RESULTS_MAX_AGE_SECONDS,
                max_bytes=RESULTS_MAX_BYTES,
                max_msg_size=RESULT_MAX_MESSAGE_BYTES,
                discard=DiscardPolicy.OLD,
                duplicate_window=DUPLICATE_WINDOW_SECONDS,
            ),
        }
        for name, config in streams.items():
            try:
                await self.js.stream_info(name)
            except StreamNotFoundError:
                await self.js.add_stream(config=config)
                continue
            try:
                await self.js.update_stream(config=config)
            except JetStreamError:
                log.exception("could not apply the limits of stream %s", name)
