"""The NATS subjects between the orchestrator and its agents.

Jobs travel on JetStream, at least once and addressed to one agent; queries are Core
NATS request-reply; results of jobs come back on JetStream; heartbeats and reply
inboxes are plain subjects each agent owns.
"""

from __future__ import annotations

JOBS_STREAM = "JOBS"
RESULTS_STREAM = "RESULTS"


CONSOLE_EVENTS = "console.*.*.evt"


class Subjects:
    """The NATS subjects between the orchestrator and its agents."""

    @staticmethod
    def job_inbox_agent(agent_id: str) -> str:
        return f"jobs.agent.{agent_id}"

    @staticmethod
    def query_inbox_agent(agent_id: str) -> str:
        return f"query.agent.{agent_id}"

    @staticmethod
    def job_progress(job_id: str, agent_id: str) -> str:
        return f"results.{job_id}.{agent_id}.progress"

    @staticmethod
    def job_completed(job_id: str, agent_id: str) -> str:
        return f"results.{job_id}.{agent_id}.completed"

    @staticmethod
    def job_failed(job_id: str, agent_id: str) -> str:
        return f"results.{job_id}.{agent_id}.failed"

    @staticmethod
    def agent_results(agent_id: str) -> str:
        """Every result an agent may publish: its own id sits in the subject, after the job's.

        The job's id stays first so that a browser following one job still subscribes to
        `results.<job>.>`; the agent's id second lets its credentials name only results
        that carry it, and lets whoever reads them check the agent ran that job.
        """
        return f"results.*.{agent_id}.>"

    @staticmethod
    def agent_heartbeat(agent_id: str) -> str:
        return f"agents.{agent_id}.heartbeat"

    @staticmethod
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

    @staticmethod
    def console_session(agent_id: str, session_id: str) -> str:
        """Every subject of one terminal session, as a single wildcard.

        Scoped under the agent first so that one grant in an agent's JWT covers all of its
        own sessions and none of anybody else's, and under the session second so that a
        browser can be handed exactly one.
        """
        return f"console.{agent_id}.{session_id}.*"

    @staticmethod
    def console_in(agent_id: str, session_id: str) -> str:
        """Keystrokes, browser to agent. Raw bytes, exactly as typed."""
        return f"console.{agent_id}.{session_id}.in"

    @staticmethod
    def console_ctl(agent_id: str, session_id: str) -> str:
        """Resize, ping, acknowledgement and resume, browser to agent. JSON."""
        return f"console.{agent_id}.{session_id}.ctl"

    @staticmethod
    def console_out(agent_id: str, session_id: str) -> str:
        """What the terminal draws, agent to browser: a sequence number, then raw bytes."""
        return f"console.{agent_id}.{session_id}.out"

    @staticmethod
    def console_evt(agent_id: str, session_id: str) -> str:
        """Ready, exit and error, agent to browser and orchestrator. JSON."""
        return f"console.{agent_id}.{session_id}.evt"

    @staticmethod
    def console_agent_inputs(agent_id: str) -> list[str]:
        """What an agent listens to across all of its sessions."""
        return [f"console.{agent_id}.*.in", f"console.{agent_id}.*.ctl"]

    @staticmethod
    def console_agent_outputs(agent_id: str) -> list[str]:
        """What an agent speaks on across all of its sessions."""
        return [f"console.{agent_id}.*.out", f"console.{agent_id}.*.evt"]
