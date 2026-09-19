"""One turn of a case: three processes, and who is allowed to do what.

The runner talks to a model and asks for tools. The bridge has the ORM and only reads.
The agent sits between them, and this is where that sitting is tested: a tool nobody
offered is refused, a customer's name never reaches the runner, and what the model wrote
comes back with the real names in it for the person who reads it.
"""

from __future__ import annotations

import json

from dooservice_protocol import AiCaseTurnArgs, CaseContext, CaseEventType, RuleBundle
from dooservice_sdk.cases.masking import Masker, MaskRule
from dooservice_sdk.cases.tools import ToolCatalog
from dooservice_sdk.cases.turn import CaseTurn
from dooservice_sdk.errors import BridgeVerbFailedError


class FakeBridge:
    def __init__(self, answers: dict | None = None, fails: str = "") -> None:
        self.answers = answers or {}
        self.fails = fails
        self.calls: list[dict] = []
        self.closed = False

    async def call(self, verb: str, **args):
        self.calls.append({"verb": verb, **args})
        if verb == self.fails:
            raise BridgeVerbFailedError(verb, "unknown_model", "sale.order does not exist")
        return self.answers.get(verb, {"rows": [], "total": 0})

    async def close(self) -> None:
        self.closed = True


class FakeConfiguration:
    def __init__(self, bridge: FakeBridge) -> None:
        self.bridge = bridge

    async def opened(self, environment_id: str, mode):
        return self.bridge


class FakeStream:
    """A runner that says whatever the test scripted, framed as Docker frames it."""

    def __init__(self, script: list[dict]) -> None:
        self.script = script
        self.written: list[dict] = []
        self.pending = bytearray()
        self.closed = False

    def frame(self, message: dict) -> bytes:
        body = (json.dumps(message) + "\n").encode()
        return bytes([1, 0, 0, 0]) + len(body).to_bytes(4, "big") + body

    async def write(self, data: bytes) -> None:
        self.written.append(json.loads(data))
        self.offer()

    def offer(self) -> None:
        if self.script:
            self.pending.extend(self.frame(self.script.pop(0)))

    async def read(self, limit: int) -> bytes:
        """A real runner keeps talking on its own; this one is nudged when it is read."""
        if not self.pending:
            self.offer()
        chunk = bytes(self.pending[:limit])
        del self.pending[:limit]
        return chunk

    async def close(self) -> None:
        self.closed = True


class FakeDocker:
    def __init__(self, stream: FakeStream) -> None:
        self.stream = stream
        self.removed: list[str] = []
        self.started: dict = {}

    async def run_hardened(self, **kwargs) -> str:
        self.started = kwargs
        return "case-container"

    async def create_exec(self, container_id: str, command: list, environment: dict, tty: bool = True) -> str:
        return "case-exec"

    async def open_exec_stream(self, exec_id: str, tty: bool = True) -> FakeStream:
        return self.stream

    async def remove_container(self, container_id: str, force: bool = False) -> None:
        self.removed.append(container_id)


def turn_args(question: str = "¿Cuántos impuestos hay?") -> AiCaseTurnArgs:
    return AiCaseTurnArgs(
        case_id="214",
        question=question,
        environment_id="e1",
        provider="anthropic",
        model="claude-opus-5",
        api_key="sk-ant-secret",
        budget_microusd=500_000,
        rules=[RuleBundle(scope="space", path="playbook.md", commit="a1b2c3d", content="Una sola lista base.")],
        context=CaseContext(project="acme", environment="ventas", odoo_version="19.0", language="es"),
    )


async def run(script: list[dict], bridge: FakeBridge | None = None, masking: list[MaskRule] | None = None):
    stream = FakeStream(script)
    docker = FakeDocker(stream)
    used = bridge or FakeBridge()
    events = []

    async def publish(event):
        events.append(event)

    answer = await CaseTurn(docker, FakeConfiguration(used), turn_args(), masking).run(publish)
    return answer, events, stream, docker, used


async def test_the_runner_is_told_what_it_may_ask_for_and_under_which_rules() -> None:
    """One catalogue, in the agent. The runner holds no copy of what it is allowed to do."""
    _, _, stream, docker, _ = await run([{"evt": "done"}])

    opening = stream.written[0]
    assert opening["question"].startswith("¿Cuántos")
    assert [tool["name"] for tool in opening["tools"]] == [spec.name for spec in ToolCatalog().specs]
    assert opening["rules"][0]["path"] == "playbook.md"
    assert opening["rules"][0]["commit"] == "a1b2c3d"
    assert docker.started["mem_limit"]


async def test_the_key_reaches_the_container_and_nothing_else_does() -> None:
    _, _, _, docker, _ = await run([{"evt": "done"}])

    assert docker.started["environment"]["DOOSERVICE_API_KEY"] == "sk-ant-secret"
    assert docker.started["volumes"] == {}


async def test_a_tool_becomes_a_verb_of_the_bridge() -> None:
    bridge = FakeBridge({"search_read": {"rows": [{"id": 1, "name": "IGV 18%"}], "total": 1}})
    script = [
        {"evt": "tool_call", "id": 1, "tool": "read_records", "args": {"model": "account.tax", "limit": 500}},
        {"evt": "message", "text": "Hay un impuesto."},
        {"evt": "done"},
    ]

    _, events, stream, _, used = await run(script, bridge)

    assert used.calls[0]["verb"] == "search_read"
    assert used.calls[0]["limit"] == 100
    assert stream.written[1]["ok"] is True
    assert stream.written[1]["result"]["rows"][0]["name"] == "IGV 18%"
    assert [event.type for event in events] == [CaseEventType.MESSAGE, CaseEventType.DONE]


async def test_a_tool_nobody_offered_is_refused_without_reaching_the_bridge() -> None:
    bridge = FakeBridge()
    script = [{"evt": "tool_call", "id": 1, "tool": "delete_everything", "args": {}}, {"evt": "done"}]

    _, _, stream, _, used = await run(script, bridge)

    assert used.calls == []
    assert stream.written[1]["ok"] is False
    assert "not a tool of this case" in stream.written[1]["error"]


async def test_a_verb_that_fails_comes_back_as_words_rather_than_as_a_crash() -> None:
    bridge = FakeBridge(fails="search_read")
    script = [
        {"evt": "tool_call", "id": 1, "tool": "read_records", "args": {"model": "sale.order"}},
        {"evt": "done"},
    ]

    _, _, stream, _, _ = await run(script, bridge)

    assert stream.written[1]["ok"] is False
    assert "unknown_model" in stream.written[1]["error"]


async def test_a_customer_s_name_never_reaches_the_runner() -> None:
    """The map of placeholders stays in the agent, on the machine the data was already on."""
    bridge = FakeBridge({"search_read": {"rows": [{"id": 7, "name": "Distribuidora Andina", "vat": "20512..."}]}})
    script = [
        {"evt": "tool_call", "id": 1, "tool": "read_records", "args": {"model": "res.partner"}},
        {"evt": "message", "text": "El cliente PARTNER_1 concentra la deuda."},
        {"evt": "done"},
    ]
    masking = [MaskRule(model="res.partner", fields=["name", "vat"])]

    _, events, stream, _, _ = await run(script, bridge, masking)

    handed = stream.written[1]["result"]["rows"][0]
    assert handed["name"] == "PARTNER_1"
    assert handed["vat"] != "20512..."
    assert events[0].text == "El cliente Distribuidora Andina concentra la deuda."


async def test_everything_is_taken_apart_when_the_turn_ends() -> None:
    """A case can sit idle for days. A container waiting all that time holds memory for
    nothing, and a bridge holds a database connection too."""
    _, _, stream, docker, used = await run([{"evt": "awaiting", "detail": "needs_human"}])

    assert docker.removed == ["case-container"]
    assert stream.closed is True
    assert used.closed is True


async def test_what_the_turn_cost_is_added_up_and_answered() -> None:
    script = [
        {"evt": "usage", "input_tokens": 18420, "output_tokens": 1203, "cost_microusd": 41200},
        {"evt": "usage", "input_tokens": 900, "output_tokens": 120, "cost_microusd": 3300},
        {"evt": "done"},
    ]

    answer, events, _, _, _ = await run(script)

    assert answer["cost_microusd"] == 44500
    assert answer["ended"] == "done"
    assert events[0].input_tokens == 18420


async def test_the_masker_gives_one_placeholder_per_value_and_puts_them_all_back() -> None:
    masker = Masker([MaskRule(model="res.partner", fields=["name"])])

    first = masker.rows("res.partner", [{"name": "Acme"}, {"name": "Acme"}, {"name": "Otra"}])
    text = masker.restore("PARTNER_1 debe más que PARTNER_2")

    assert [row["name"] for row in first] == ["PARTNER_1", "PARTNER_1", "PARTNER_2"]
    assert text == "Acme debe más que Otra"
