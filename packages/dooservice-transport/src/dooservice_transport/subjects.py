from __future__ import annotations

JOBS_STREAM    = "JOBS"
RESULTS_STREAM = "RESULTS"

# ── Async jobs (JetStream — at-least-once, addressed to one agent) ───────────

def job_inbox_agent(agent_id: str) -> str:
    return f"jobs.agent.{agent_id}"


# ── Sync queries (Core NATS — request-reply) ──────────────────────────────────

def query_inbox_agent(agent_id: str) -> str:
    return f"query.agent.{agent_id}"


# ── Results (JetStream — async jobs only) ────────────────────────────────────

def job_results(job_id: str) -> str:
    return f"results.{job_id}.>"


def job_progress(job_id: str) -> str:
    return f"results.{job_id}.progress"


def job_completed(job_id: str) -> str:
    return f"results.{job_id}.completed"


def job_failed(job_id: str) -> str:
    return f"results.{job_id}.failed"


# ── Heartbeat ─────────────────────────────────────────────────────────────────

def agent_heartbeat(agent_id: str) -> str:
    return f"agents.{agent_id}.heartbeat"


# ── Reply inboxes ─────────────────────────────────────────────────────────────

def agent_inbox_prefix(agent_id: str) -> str:
    """Where this agent receives replies and push-consumer deliveries.

    Clients default to a shared `_INBOX` prefix, which under per-identity
    credentials would mean granting every agent `_INBOX.>` — every other client's
    replies included. Its own subtree keeps that grant narrow.

    Both sides derive the prefix from here on purpose: the agent connects with it,
    the orchestrator writes it into the agent's JWT, and a disagreement is an agent
    that connects fine and then hangs on its first job.
    """
    return f"_INBOX_agent_{agent_id}"


def console_session(agent_id: str, session_id: str) -> str:
    """Every subject of one terminal session, as a single wildcard.

    Scoped under the agent first so that one grant in an agent's JWT covers all of its
    own sessions and none of anybody else's, and under the session second so that a
    browser can be handed exactly one.
    """
    return f"console.{agent_id}.{session_id}.*"


def console_in(agent_id: str, session_id: str) -> str:
    """Keystrokes, browser to agent. Raw bytes, exactly as typed."""
    return f"console.{agent_id}.{session_id}.in"


def console_ctl(agent_id: str, session_id: str) -> str:
    """Resize, ping, acknowledgement and resume, browser to agent. JSON."""
    return f"console.{agent_id}.{session_id}.ctl"


def console_out(agent_id: str, session_id: str) -> str:
    """What the terminal draws, agent to browser: a sequence number, then raw bytes."""
    return f"console.{agent_id}.{session_id}.out"


def console_evt(agent_id: str, session_id: str) -> str:
    """Ready, exit and error, agent to browser and orchestrator. JSON."""
    return f"console.{agent_id}.{session_id}.evt"


def console_agent_inputs(agent_id: str) -> list[str]:
    """What an agent listens to across all of its sessions."""
    return [f"console.{agent_id}.*.in", f"console.{agent_id}.*.ctl"]


def console_agent_outputs(agent_id: str) -> list[str]:
    """What an agent speaks on across all of its sessions."""
    return [f"console.{agent_id}.*.out", f"console.{agent_id}.*.evt"]


CONSOLE_EVENTS = "console.*.*.evt"


def case_evt(agent_id: str, case_id: str) -> str:
    """What happened in a case turn, agent to browser and orchestrator. JSON per event.

    Named by agent as well as by case for the same reason a console session is: an agent
    may only speak on its own subjects, so an event about somebody else's case cannot be
    published by a server that does not carry it.
    """
    return f"case.{agent_id}.{case_id}.evt"


def case_agent_outputs(agent_id: str) -> list[str]:
    """What an agent speaks on across all of its cases."""
    return [f"case.{agent_id}.*.evt"]


CASE_EVENTS = "case.*.*.evt"
