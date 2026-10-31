"""Which inboxes an agent listens on.

Its own, and nothing else. Every server belongs to one organization, so there is no
shared work queue to pull from — and a subscription by region would let one customer's
box take work addressed to another's.

Worth pinning rather than reading off the code: the orchestrator writes the matching
grants into each agent's credentials, and a subscription without a grant is an agent
that connects and then never receives a job.
"""

from __future__ import annotations

from dooservice_transport.agent import AgentTransport
from dooservice_transport.inboxes import MessageHandler
from dooservice_transport.protocol.messages import JobSubmit
from nats.js.api import ConsumerConfig


class RecordingClient:
    """Stands in for a NATS connection or JetStream context, remembering subjects."""

    def __init__(self) -> None:
        self.subscriptions: list[tuple[str, dict[str, str]]] = []

    async def subscribe(
        self, subject: str, *, cb: MessageHandler, durable: str = "", config: ConsumerConfig | None = None
    ) -> None:
        self.subscriptions.append((subject, {"durable": durable} if durable else {}))
        self.config = config

    @property
    def subjects(self) -> list[str]:
        return [subject for subject, _ in self.subscriptions]


async def subscriptions_of() -> tuple[RecordingClient, RecordingClient]:
    transport = AgentTransport(
        nats_url="nats://unused:4222",
        agent_id="agent-7",
        region="eu-west",
    )
    nc, js = RecordingClient(), RecordingClient()

    async def no_job(job: JobSubmit) -> None:
        raise AssertionError("handler must not run during subscription setup")

    async def no_query(kind: str, args: dict) -> dict:
        raise AssertionError("handler must not run during subscription setup")

    await transport.listen(js, nc, no_job, no_query)
    return nc, js


async def test_an_agent_listens_only_on_its_own_subjects() -> None:
    nc, js = await subscriptions_of()

    assert js.subjects == ["jobs.agent.agent-7"]
    assert nc.subjects == ["query.agent.agent-7"]


async def test_a_region_is_never_subscribed_to() -> None:
    """The region is telemetry — where the machine is. It is not an address, and
    listening on one would be listening to every tenant in it."""
    nc, js = await subscriptions_of()

    assert not any("region" in subject for subject in js.subjects + nc.subjects)


async def test_an_agent_keeps_its_own_durable_consumer() -> None:
    _, js = await subscriptions_of()

    assert dict(js.subscriptions)["jobs.agent.agent-7"]["durable"] == "agent-agent-7"


async def test_its_queue_is_created_by_name_so_the_filter_travels_in_the_subject() -> None:
    """The server checks a filter in the subject against the one asked for; the orchestrator
    grants creating only `...CREATE.JOBS.agent-<id>.jobs.agent.<id>`, and nats-py puts the
    filter there only for a consumer created by name."""
    _, js = await subscriptions_of()

    assert js.config is not None
    assert js.config.name == js.config.durable_name == "agent-agent-7"
