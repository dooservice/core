from __future__ import annotations

import msgspec

# ── Async jobs — Orchestrator → Agent (JetStream) ────────────────────────────

class JobSubmit(msgspec.Struct):
    job_id: str
    kind:   str
    args:   dict


# ── Sync queries — Orchestrator → Agent (Core NATS request-reply) ────────────

class QueryRequest(msgspec.Struct):
    kind: str
    args: dict


class QueryResponse(msgspec.Struct):
    ok:    bool
    data:  dict | None = None
    error: str  | None = None


# ── Async results — Agent → Orchestrator (JetStream) ─────────────────────────

class JobProgress(msgspec.Struct):
    job_id: str
    stage:  str
    pct:    int


class JobCompleted(msgspec.Struct):
    job_id: str
    result: dict


class JobFailed(msgspec.Struct):
    job_id: str
    error:  str


class EnvironmentUsage(msgspec.Struct):
    """What one environment is consuming, as the agent last measured it.

    `measured_at` rather than "now": the sizes are expensive to compute, so the agent
    refreshes them on a slow cycle and repeats the last reading in between. Sending
    the moment of measurement lets the orchestrator tell a fresh number from a
    repeated one instead of assuming every heartbeat carries new information.
    """

    environment_id:      str
    #: What the customer calls it. Two development environments on one project are
    #: otherwise indistinguishable in anything that reports usage.
    environment_name:    str
    project_id:          str
    mode:                str
    runtime_state:       str
    workers:             int = 0
    db_bytes:            int = 0
    filestore_bytes:     int = 0
    backup_local_bytes:  int = 0
    backup_remote_bytes: int = 0
    measured_at:         str = ""


class GitdState(msgspec.Struct):
    """How this server's gitd is doing, as the agent sees it on each heartbeat.

    `installed` is whether the updater put its binary in place; `version` is what it
    answers with, and empty when it does not answer — the server then does its git
    itself, which works and is worth knowing. `pools_bytes` is the disk its pools take.
    """

    installed:   bool = False
    version:     str  = ""
    pools_bytes: int  = 0


class AgentHeartbeat(msgspec.Struct):
    agent_id:          str
    region:            str
    #: The address the platform points DNS records at. Reported rather than
    #: configured centrally because it is a fact about this machine that only this
    #: machine can see, and unlike the domain it once carried, claiming somebody
    #: else's IP wins an agent nothing: the records live in a zone it cannot reach.
    server_ip:         str          = ""
    uptime_seconds:    int          = 0
    last_backup_at:    str | None   = None
    last_backup_ok:    bool | None  = None
    cpu_percent:       float | None = None
    mem_percent:       float | None = None
    mem_used_gb:       float | None = None
    mem_total_gb:      float | None = None
    disk_used_gb:      float | None = None
    disk_total_gb:     float | None = None
    usage:             list[EnvironmentUsage] = msgspec.field(default_factory=list)
    #: What this agent can do beyond the baseline, as `name/version`. Empty on agents
    #: older than the field, which is exactly what the orchestrator should assume of
    #: them: a console offered to an agent that cannot open one is a tab that spins.
    capabilities:      list[str] = msgspec.field(default_factory=list)
    #: The public half of this agent's sealing key, so the orchestrator can send it a
    #: credential nobody else can read — not the broker, not a capture of the traffic,
    #: not a restored backup of the orchestrator's database. Empty on agents older than
    #: the field, and the orchestrator then sends no credential at all.
    sealing_key:       str = ""
    #: The release this agent runs. Empty on agents older than the field.
    agent_version:     str = ""
    #: A release this server tried to update to and rolled back from, so the panel
    #: can say so instead of showing an update that never arrives.
    update_failed:     str = ""
    gitd:              GitdState = msgspec.field(default_factory=GitdState)


