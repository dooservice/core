"""One answer writes no more than the orchestrator allowed for its task.

The ceiling travels with the sealed account, so a question cannot be billed like a
module being built. An account from an older orchestrator carries none, and the agent
keeps its own.
"""

from __future__ import annotations

import json
from pathlib import Path

from dooservice_sdk.brain.constants import MAX_OUTPUT_TOKENS

from .brain_provider import Server

FACTS = {"module:sale": {"kind": "module", "name": "Sales", "origin": "odoo"}}


async def asked_ceiling(tmp_path: Path, max_output_tokens: int) -> int:
    server = Server(tmp_path)
    server.store.write(server.store.facts, {"facts": FACTS})
    await server.draft(max_output_tokens=max_output_tokens)
    return json.loads(server.provider.requests[0].content)["max_tokens"]


async def test_the_ceiling_the_account_carries_is_the_one_asked(tmp_path: Path) -> None:
    assert await asked_ceiling(tmp_path, 2_000) == 2_000


async def test_without_one_the_agent_keeps_its_own(tmp_path: Path) -> None:
    assert await asked_ceiling(tmp_path, 0) == MAX_OUTPUT_TOKENS
