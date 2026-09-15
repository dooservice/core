"""What an agent needs from its transport to carry AI cases.

An agent that advertises cases its connection cannot carry offers a case that is
accepted and never answers; and a reveal subject that the orchestrator's wildcard
also matched would hand it the values the masking exists to keep away from it.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

from dooservice_transport import subjects
from dooservice_transport.agent import AgentTransport
from dooservice_transport.credentials import render
import msgspec

from dooservice_protocol import (
    AiCaseTurnArgs,
    AiProvider,
    CaseEvent,
    CaseEventType,
    MaskRule,
    ModelPrice,
    RevealRequest,
)

SEED = "SUAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"


def jwt_allowing(publish: list[str], subscribe: list[str]) -> str:
    claims = {"exp": 1, "nats": {"pub": {"allow": publish}, "sub": {"allow": subscribe}}}
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"aGVhZGVy.{body}.c2ln"


def transport_with(tmp_path: Path, jwt: str) -> AgentTransport:
    creds = tmp_path / "agent.creds"
    creds.write_text(render(jwt, SEED))
    transport = AgentTransport(nats_url="nats://unused:4222", agent_id="agent-7", region="", creds_path=str(creds))
    transport.remember_identity()
    return transport


def test_a_connection_granted_its_own_case_subjects_can_serve_cases(tmp_path: Path) -> None:
    jwt = jwt_allowing(subjects.case_agent_outputs("agent-7"), subjects.case_agent_inputs("agent-7"))

    assert transport_with(tmp_path, jwt).can_serve_cases()


def test_console_grants_alone_do_not_serve_cases(tmp_path: Path) -> None:
    jwt = jwt_allowing(subjects.console_agent_outputs("agent-7"), subjects.console_agent_inputs("agent-7"))

    assert not transport_with(tmp_path, jwt).can_serve_cases()


def test_the_events_wildcard_does_not_reach_reveal() -> None:
    reveal = subjects.case_reveal("agent-7", "case-1")

    assert subjects.CASE_EVENTS.split(".")[-1] != reveal.split(".")[-1]
    assert subjects.case_evt("agent-7", "case-1").split(".")[:-1] == reveal.split(".")[:-1]


def test_a_turn_and_its_events_survive_the_wire() -> None:
    turn = AiCaseTurnArgs(
        case_id="case-1", environment_id="env", text="¿Cuántas facturas?", provider=AiProvider.OPENAI,
        api_key="sk-proj", model="gpt-5.5", price=ModelPrice(input=5, output=30, cache_read=0.5, cache_write=5),
        budget_microusd=1000, masking=[MaskRule("res.partner", ("email",))],
    )
    event = CaseEvent(type=CaseEventType.TOOL_CALL, seq=3, tool="count_records", arguments={"model": "account.move"})

    assert msgspec.json.decode(msgspec.json.encode(turn), type=AiCaseTurnArgs) == turn
    assert msgspec.json.decode(msgspec.json.encode(event), type=CaseEvent) == event
    request = RevealRequest(texts=["«EMAIL_1»"])

    assert msgspec.json.decode(msgspec.json.encode(request), type=RevealRequest) == request
