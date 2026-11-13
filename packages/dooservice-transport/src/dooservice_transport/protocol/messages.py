"""The messages on the bus.

Jobs go from the orchestrator to an agent on JetStream, queries on Core NATS
request-reply, and an agent's results come back on JetStream.
"""

from __future__ import annotations

import msgspec

from .server_state import GitdState, PlatformState


class JobSubmit(msgspec.Struct):
    job_id: str
    kind: str
    args: dict


class QueryRequest(msgspec.Struct):
    kind: str
    args: dict


class QueryResponse(msgspec.Struct):
    """`code` and `params` name a refusal for the panel; both are empty from agents older
    than them, which send `error` alone."""

    ok: bool
    data: dict | None = None
    error: str | None = None
    code: str = ""
    params: dict[str, str | int] = msgspec.field(default_factory=dict)


class JobProgress(msgspec.Struct):
    job_id: str
    stage: str
    pct: int


class JobCompleted(msgspec.Struct):
    job_id: str
    result: dict


class JobFailed(msgspec.Struct):
    """`error` is the English detail every orchestrator reads; `code` and `params`, empty
    from agents older than them, name the failure for the panel."""

    job_id: str
    error: str
    code: str = ""
    params: dict[str, str | int] = msgspec.field(default_factory=dict)


class EnvironmentUsage(msgspec.Struct):
    """What one environment is consuming, as the agent last measured it.

    `measured_at` rather than "now": the sizes are expensive to compute, so the agent
    refreshes them on a slow cycle and repeats the last reading in between. Sending
    the moment of measurement lets the orchestrator tell a fresh number from a
    repeated one instead of assuming every heartbeat carries new information.
    """

    environment_id: str
    #: What the customer calls it. Two development environments on one project are
    #: otherwise indistinguishable in anything that reports usage.
    environment_name: str
    project_id: str
    mode: str
    runtime_state: str
    workers: int = 0
    db_bytes: int = 0
    filestore_bytes: int = 0
    backup_local_bytes: int = 0
    backup_remote_bytes: int = 0
    measured_at: str = ""
    #: A production Odoo that has answered nothing but errors for three minutes while its
    #: container runs: its database unreachable, or its modules failing to load.
    failing: bool = False
    #: The container as Docker has it (`running`, `restarting`, `exited`…), or empty when
    #: it has none. Empty too on agents older than the field, which says nothing.
    container_status: str = ""
    #: Its healthcheck's verdict: `healthy`, `unhealthy`, `starting`, or empty.
    health: str = ""
    #: Times Docker restarted it since it was created. It grows on a crash loop.
    restart_count: int = 0
    #: Whether the kernel killed it for memory the last time it stopped.
    oom_killed: bool = False
    memory_bytes: int = 0
    memory_limit_bytes: int = 0
    #: Of one core: 100 is one core busy all the time.
    cpu_percent: float = 0.0
    #: What the proxy served it over the last hour: requests, those the server failed (5xx),
    #: and the time 95 in 100 were answered within, in milliseconds.
    requests: int = 0
    server_errors: int = 0
    p95_ms: int = 0
    #: Restarts the agent gave it this hour because it stopped answering.
    revived: int = 0


class AgentHeartbeat(msgspec.Struct):
    agent_id: str
    region: str
    #: The address the platform points DNS records at. Reported rather than
    #: configured centrally because it is a fact about this machine that only this
    #: machine can see, and unlike the domain it once carried, claiming somebody
    #: else's IP wins an agent nothing: the records live in a zone it cannot reach.
    server_ip: str = ""
    uptime_seconds: int = 0
    last_backup_at: str | None = None
    last_backup_ok: bool | None = None
    cpu_percent: float | None = None
    mem_percent: float | None = None
    mem_used_gb: float | None = None
    mem_total_gb: float | None = None
    disk_used_gb: float | None = None
    disk_total_gb: float | None = None
    usage: list[EnvironmentUsage] = msgspec.field(default_factory=list)
    #: What this agent can do beyond the baseline, as `name/version`. Empty on agents
    #: older than the field, which is exactly what the orchestrator should assume of
    #: them: a console offered to an agent that cannot open one is a tab that spins.
    capabilities: list[str] = msgspec.field(default_factory=list)
    #: The public half of this agent's sealing key, so the orchestrator can send it a
    #: credential nobody else can read — not the broker, not a capture of the traffic,
    #: not a restored backup of the orchestrator's database. Empty on agents older than
    #: the field, and the orchestrator then sends no credential at all.
    sealing_key: str = ""
    #: The release this agent runs. Empty on agents older than the field.
    agent_version: str = ""
    #: A release this server tried to update to and rolled back from, so the panel
    #: can say so instead of showing an update that never arrives.
    update_failed: str = ""
    gitd: GitdState = msgspec.field(default_factory=GitdState)
    platform: PlatformState = msgspec.field(default_factory=PlatformState)
    #: The ids of the jobs this agent is running now. A job the orchestrator has as
    #: running and this list leaves out was cut off by a restart. None on agents older
    #: than the field, whose silence says nothing.
    running_jobs: list[str] | None = None
    #: Each shared container (Postgres, pgdog, Traefik) by name, with its health or, when
    #: it has no healthcheck, its state; empty for one that is not there. None on agents
    #: older than the field.
    infrastructure: dict[str, str] | None = None
