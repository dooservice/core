"""What an agent needs from its transport to carry terminal sessions.

Two things that fail silently when they are wrong. An agent that advertises consoles
its connection is not allowed to carry offers a tab that opens and never draws. And a
slow query that holds up every other query makes a whole server look unreachable while
one console is starting.
"""

from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path

from dooservice_transport.agent import AgentTransport
from dooservice_transport.credentials import CredentialsFile
from dooservice_transport.inboxes import MessageHandler
from dooservice_transport.protocol.messages import JobSubmit, QueryRequest, QueryResponse
from dooservice_transport.subjects import Subjects
import msgspec
from nats.aio.client import Client
from nats.aio.msg import Msg
from nats.js.api import ConsumerConfig

SEED = "SUAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"


def jwt_allowing(publish: list[str], subscribe: list[str]) -> str:
    claims = {"exp": 1, "nats": {"pub": {"allow": publish}, "sub": {"allow": subscribe}}}
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"aGVhZGVy.{body}.c2ln"


def transport_with(tmp_path: Path, jwt: str, agent_id: str = "agent-7") -> AgentTransport:
    creds = tmp_path / "agent.creds"
    creds.write_text(CredentialsFile.render(jwt, SEED))
    transport = AgentTransport(nats_url="nats://unused:4222", agent_id=agent_id, region="", creds_path=str(creds))
    transport.remember_identity()
    return transport


def test_grants_read_back_what_the_jwt_allows() -> None:
    publish, subscribe = CredentialsFile.grants(jwt_allowing(["results.>"], ["jobs.agent.a"]))

    assert publish == {"results.>"}
    assert subscribe == {"jobs.agent.a"}


def test_an_unreadable_jwt_grants_nothing() -> None:
    assert CredentialsFile.grants("not-a-jwt") == (set(), set())


def test_a_connection_granted_its_own_console_subjects_can_serve_consoles(tmp_path: Path) -> None:
    jwt = jwt_allowing(Subjects.console_agent_outputs("agent-7"), Subjects.console_agent_inputs("agent-7"))

    assert transport_with(tmp_path, jwt).can_serve_consoles()


def test_another_agents_console_grants_do_not_count(tmp_path: Path) -> None:
    jwt = jwt_allowing(Subjects.console_agent_outputs("agent-8"), Subjects.console_agent_inputs("agent-8"))

    assert not transport_with(tmp_path, jwt).can_serve_consoles()


def test_a_replacement_on_disk_changes_nothing_until_the_next_connect(tmp_path: Path) -> None:
    """The client reads the file only when it connects. Advertising what the new file
    allows would promise a console the live connection cannot carry."""
    transport = transport_with(tmp_path, jwt_allowing([], []))

    Path(transport.creds_path).write_text(
        CredentialsFile.render(
            jwt_allowing(Subjects.console_agent_outputs("agent-7"), Subjects.console_agent_inputs("agent-7")),
            SEED,
        )
    )

    assert not transport.can_serve_consoles()
    transport.remember_identity()
    assert transport.can_serve_consoles()


class CallbackClient:
    """A NATS connection that keeps the callbacks it is handed."""

    def __init__(self) -> None:
        self.callbacks: dict[str, MessageHandler] = {}

    async def subscribe(
        self, subject: str, *, cb: MessageHandler, durable: str = "", config: ConsumerConfig | None = None
    ) -> None:
        self.callbacks[subject] = cb


class FakeMessage(Msg):
    """A query as it reaches the agent, recording that it was answered."""

    def __init__(self, kind: str, answered: list[str]) -> None:
        super().__init__(_client=Client(), data=msgspec.json.encode(QueryRequest(kind=kind, args={})))
        self.kind = kind
        self.answered = answered

    async def respond(self, data: bytes) -> None:
        msgspec.json.decode(data, type=QueryResponse)
        self.answered.append(self.kind)


async def test_a_slow_query_does_not_hold_up_the_next_one() -> None:
    transport = AgentTransport(nats_url="nats://unused:4222", agent_id="agent-7", region="")
    nc, js = CallbackClient(), CallbackClient()

    async def handler(kind: str, _: dict) -> dict:
        if kind == "slow":
            await asyncio.sleep(0.2)
        return {}

    async def no_job(job: JobSubmit) -> None:
        raise AssertionError("no job is submitted in this test")

    await transport.listen(js, nc, no_job, handler)
    on_query = nc.callbacks[Subjects.query_inbox_agent("agent-7")]
    answered: list[str] = []

    await on_query(FakeMessage("slow", answered))
    await on_query(FakeMessage("fast", answered))
    await asyncio.sleep(0.3)

    assert answered == ["fast", "slow"]
