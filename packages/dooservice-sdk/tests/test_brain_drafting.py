"""The AI drafting processes: with the facts only, the key in one header, and its cost told back.

The key arrives sealed for this server and is opened in memory for the request. It must
not end up in a file, in the question, or in what the job answers.
"""

from __future__ import annotations

import json
from pathlib import Path

from dooservice_sdk.brain.processes import BrainProcesses

from .brain_provider import KEY, Server

FACTS = {"model:sale.order": {"kind": "model", "name": "Sales Order", "rows": 1200}}


async def test_the_processes_come_back_drafted_with_what_they_cost(tmp_path: Path) -> None:
    server = Server(tmp_path)
    server.store.write(server.store.facts, {"facts": FACTS})

    result = await server.draft()

    assert result == {
        "called": True,
        "drafted": 1,
        "usage": {"model": "claude-haiku-5-5", "input_tokens": 900, "output_tokens": 300},
    }
    process = BrainProcesses(server.store).find("quote-to-cash")
    assert process["state"] == "draft"
    assert process["steps"][0]["facts"] == ["model:sale.order"], "an id the facts do not have is dropped"


async def test_the_key_is_one_header_and_nothing_else(tmp_path: Path) -> None:
    server = Server(tmp_path)
    server.store.write(server.store.facts, {"facts": FACTS})

    result = await server.draft()

    request = server.provider.requests[0]
    assert request.headers["x-api-key"] == KEY
    assert KEY not in request.content.decode()
    assert KEY not in json.dumps(result)
    written = [path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()]
    assert written
    assert not [content for content in written if KEY.encode() in content]


async def test_the_question_is_the_facts_and_nothing_more(tmp_path: Path) -> None:
    server = Server(tmp_path)
    server.store.write(server.store.facts, {"facts": FACTS})

    await server.draft()

    question = json.loads(server.provider.requests[0].content)["messages"][0]["content"]
    assert question.splitlines()[1:] == ['model:sale.order | Sales Order | {"rows": 1200}']


async def test_with_nothing_changed_the_model_is_not_asked(tmp_path: Path) -> None:
    server = Server(tmp_path)
    server.store.write(server.store.facts, {"facts": FACTS})
    await server.draft()

    assert await server.draft() == {"called": False, "drafted": 0}
    assert len(server.provider.requests) == 1
