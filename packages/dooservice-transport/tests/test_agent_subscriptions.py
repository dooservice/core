"""Which inboxes an agent listens on.

The region inbox is a shared work queue carrying every tenant's jobs for that
region. A dedicated agent — one running on a customer's own server — must take
work addressed to it and nothing else.
"""

from __future__ import annotations

from typing import Any

from dooservice_transport.agent import AgentTransport


class RecordingClient:
    """Stands in for a NATS connection or JetStream context, remembering subjects."""

    def __init__(self) -> None:
        self.subscriptions: list[tuple[str, dict[str, Any]]] = []

    async def subscribe(self, subject: str, **kwargs: Any) -> None:
        kwargs.pop("cb", None)
        self.subscriptions.append((subject, kwargs))

    @property
    def subjects(self) -> list[str]:
        return [subject for subject, _ in self.subscriptions]


async def subscriptions_of(*, dedicated: bool) -> tuple[RecordingClient, RecordingClient]:
    transport = AgentTransport(
        nats_url="nats://unused:4222",
        agent_id="agent-7",
        region="eu-west",
        dedicated=dedicated,
    )
    nc, js = RecordingClient(), RecordingClient()
    transport.nc, transport.js = nc, js  # type: ignore[assignment]

    async def never_called(*_: Any, **__: Any) -> Any:  # pragma: no cover
        raise AssertionError("handler must not run during subscription setup")

    await transport.start(never_called, never_called)
    return nc, js


async def test_a_fleet_agent_takes_both_region_and_direct_work() -> None:
    nc, js = await subscriptions_of(dedicated=False)

    assert js.subjects == ["jobs.region.eu-west", "jobs.agent.agent-7"]
    assert nc.subjects == ["query.region.eu-west", "query.agent.agent-7"]


async def test_a_fleet_agent_joins_the_shared_region_queue() -> None:
    _, js = await subscriptions_of(dedicated=False)
    region_subscription = dict(js.subscriptions)["jobs.region.eu-west"]

    assert region_subscription["queue"] == "workers-eu-west"
    assert region_subscription["durable"] == "workers-eu-west"


async def test_a_dedicated_agent_never_touches_the_region_queue() -> None:
    nc, js = await subscriptions_of(dedicated=True)

    assert js.subjects == ["jobs.agent.agent-7"]
    assert nc.subjects == ["query.agent.agent-7"]


async def test_a_dedicated_agent_keeps_its_own_durable_consumer() -> None:
    _, js = await subscriptions_of(dedicated=True)

    assert dict(js.subscriptions)["jobs.agent.agent-7"]["durable"] == "agent-agent-7"
