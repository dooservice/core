from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Coroutine
import logging
from pathlib import Path
from typing import Any

import msgspec
import nats
from nats.aio.client import Client as NatsClient
from nats.aio.msg import Msg
import nats.js

from dooservice_protocol import Failure
from dooservice_transport.credentials import CredentialsFile
from dooservice_transport.subjects import Subjects

from .auth import AuthOptions
from .inboxes import DurableSubscriber, Subscriber
from .job_queue import JobQueue
from .protocol.messages import (
    AgentHeartbeat,
    EnvironmentUsage,
    GitdState,
    JobCompleted,
    JobFailed,
    JobProgress,
    JobSubmit,
    PlatformState,
    QueryRequest,
    QueryResponse,
)
from .tls import NatsTls

log = logging.getLogger(__name__)

AsyncJobHandler = Callable[[JobSubmit], Coroutine[Any, Any, None]]
SyncQueryHandler = Callable[[str, dict], Awaitable[dict]]
Describe = Callable[[BaseException], Failure]


class AgentTransport:
    def __init__(
        self,
        nats_url: str,
        agent_id: str,
        region: str,
        server_ip: str = "",
        creds_path: str = "",
        inbox_prefix: str = "",
    ) -> None:
        self.nats_url = nats_url
        self.agent_id = agent_id
        self.region = region
        self.server_ip = server_ip
        self.creds_path = creds_path
        self.inbox_prefix = inbox_prefix
        self.nc: NatsClient | None = None
        self.js: nats.js.JetStreamContext | None = None
        self.connected_jwt: str = ""

    async def connect(self) -> None:
        options: dict[str, Any] = {}
        if self.inbox_prefix:
            options["inbox_prefix"] = self.inbox_prefix
        nc = await nats.connect(
            self.nats_url,
            **AuthOptions.auth_options(self.creds_path),
            **NatsTls.connect_options(self.nats_url),
            **options,
            reconnect_time_wait=2,
            max_reconnect_attempts=-1,
            error_cb=self.on_error,
            disconnected_cb=self.on_disconnect,
            reconnected_cb=self.on_reconnect,
        )
        self.nc = nc
        self.js = nc.jetstream()
        self.remember_identity()
        log.info("Agent %s connected to NATS", self.agent_id)

    def remember_identity(self) -> None:
        """Note which JWT the live connection authenticated with.

        The client reads the credentials file on every (re)connect, and only then. A
        replacement written while connected changes nothing until the next reconnect,
        so what this connection may do is decided by the file as it was at that moment
        — not by whatever is on disk now.
        """
        document = Path(self.creds_path).read_text() if Path(self.creds_path).exists() else ""
        self.connected_jwt = CredentialsFile.read_jwt(document) or ""

    def can_serve_consoles(self) -> bool:
        """Whether this connection is allowed to carry terminal sessions."""
        publish, subscribe = CredentialsFile.grants(self.connected_jwt)
        return (
            set(Subjects.console_agent_outputs(self.agent_id)) <= publish
            and set(Subjects.console_agent_inputs(self.agent_id)) <= subscribe
        )

    async def close(self) -> None:
        if self.nc:
            await self.nc.drain()

    async def start(
        self, async_handler: AsyncJobHandler, sync_handler: SyncQueryHandler, describe: Describe = Failure.of
    ) -> None:
        assert self.nc is not None
        assert self.js is not None
        await self.listen(self.js, self.nc, async_handler, sync_handler, describe)

    async def listen(
        self,
        stream: DurableSubscriber,
        connection: Subscriber,
        async_handler: AsyncJobHandler,
        sync_handler: SyncQueryHandler,
        describe: Describe = Failure.of,
    ) -> None:
        """Its own subjects and nothing else.

        There is no shared queue to pull from: every server belongs to one organization,
        and a region grant would let one customer's box take work addressed to another's.
        A refused query is answered with what `describe` makes of its error.
        """
        pending_jobs: set[asyncio.Task] = set()

        async def on_async_job(msg: Msg) -> None:
            job = msgspec.json.decode(msg.data, type=JobSubmit)
            await msg.ack()
            task = asyncio.create_task(async_handler(job))
            pending_jobs.add(task)
            task.add_done_callback(pending_jobs.discard)

        async def answer_query(msg: Msg) -> None:
            query = msgspec.json.decode(msg.data, type=QueryRequest)
            try:
                data = await sync_handler(query.kind, query.args)
                await msg.respond(msgspec.json.encode(QueryResponse(ok=True, data=data)))
            except Exception as error:
                failure = describe(error)
                refused = QueryResponse(ok=False, error=failure.detail, code=failure.code, params=failure.params)
                await msg.respond(msgspec.json.encode(refused))

        async def on_sync_query(msg: Msg) -> None:
            """Each query in its own task.

            The client runs one subscription's callbacks one after another, so awaiting
            the handler here made every query to this agent wait behind the slowest —
            a status check queued behind a database health scan until the orchestrator
            gave up on both.
            """
            task = asyncio.create_task(answer_query(msg))
            pending_jobs.add(task)
            task.add_done_callback(pending_jobs.discard)

        agent_consumer = f"agent-{self.agent_id}"

        await JobQueue(stream).bind(Subjects.job_inbox_agent(self.agent_id), agent_consumer, on_async_job)
        await connection.subscribe(Subjects.query_inbox_agent(self.agent_id), cb=on_sync_query)
        log.info("Agent %s ready (region=%s)", self.agent_id, self.region or "-")

    async def report_progress(self, job_id: str, stage: str, pct: int) -> None:
        assert self.js is not None
        await self.js.publish(
            Subjects.job_progress(job_id, self.agent_id),
            msgspec.json.encode(JobProgress(job_id=job_id, stage=stage, pct=pct)),
        )

    async def report_completed(self, job_id: str, result: dict) -> None:
        assert self.js is not None
        await self.js.publish(
            Subjects.job_completed(job_id, self.agent_id),
            msgspec.json.encode(JobCompleted(job_id=job_id, result=result)),
        )

    async def report_failed(self, job_id: str, failure: Failure) -> None:
        assert self.js is not None
        failed = JobFailed(job_id=job_id, error=failure.detail, code=failure.code, params=failure.params)
        await self.js.publish(Subjects.job_failed(job_id, self.agent_id), msgspec.json.encode(failed))

    async def send_heartbeat(
        self,
        uptime_seconds: int = 0,
        last_backup_at: str | None = None,
        last_backup_ok: bool | None = None,
        cpu_percent: float | None = None,
        mem_percent: float | None = None,
        mem_used_gb: float | None = None,
        mem_total_gb: float | None = None,
        disk_used_gb: float | None = None,
        disk_total_gb: float | None = None,
        usage: list[EnvironmentUsage] | None = None,
        capabilities: list[str] | None = None,
        sealing_key: str = "",
        agent_version: str = "",
        update_failed: str = "",
        gitd: GitdState | None = None,
        platform: PlatformState | None = None,
        running_jobs: list[str] | None = None,
        infrastructure: dict[str, str] | None = None,
    ) -> None:
        assert self.nc is not None
        await self.nc.publish(
            Subjects.agent_heartbeat(self.agent_id),
            msgspec.json.encode(
                AgentHeartbeat(
                    agent_id=self.agent_id,
                    region=self.region,
                    server_ip=self.server_ip,
                    uptime_seconds=uptime_seconds,
                    last_backup_at=last_backup_at,
                    last_backup_ok=last_backup_ok,
                    cpu_percent=cpu_percent,
                    mem_percent=mem_percent,
                    mem_used_gb=mem_used_gb,
                    mem_total_gb=mem_total_gb,
                    disk_used_gb=disk_used_gb,
                    disk_total_gb=disk_total_gb,
                    usage=usage or [],
                    capabilities=capabilities or [],
                    sealing_key=sealing_key,
                    agent_version=agent_version,
                    update_failed=update_failed,
                    gitd=gitd or GitdState(),
                    platform=platform or PlatformState(),
                    running_jobs=running_jobs,
                    infrastructure=infrastructure,
                )
            ),
        )

    async def on_error(self, error: Exception) -> None:
        log.error("NATS error on agent %s: %s", self.agent_id, error)

    async def on_disconnect(self) -> None:
        log.warning("Agent %s disconnected from NATS", self.agent_id)

    async def on_reconnect(self) -> None:
        self.remember_identity()
        log.info("Agent %s reconnected to NATS", self.agent_id)
