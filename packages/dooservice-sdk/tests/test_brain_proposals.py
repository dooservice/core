"""The brain proposes improvements from what a consultant reads, never twice, each decided once.

A proposal must stand on the memory or a process it was shown; one of a kind the brain
may not propose, or a request that would be a development, is dropped. With nothing in
the memory to stand on, the model is not asked.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from dooservice_protocol import BrainProposalArgs, BrainProposeArgs
from dooservice_sdk.brain import BrainProposing, BrainService
from dooservice_sdk.brain.errors import UnknownProposalError
from dooservice_sdk.brain.memory import BrainMemory
from dooservice_sdk.brain.proposals import BrainProposals
from dooservice_sdk.brain.propose_prompt import ProposePrompt

from .brain_provider import Provider, Server

PROPOSED = {
    "proposals": [
        {"kind": "request", "title": "Discounts board", "text": "A board", "request_kind": "view", "why": ["m1"]},
        {"kind": "request", "title": "Bank link", "request_kind": "build", "why": ["m1"]},
        {"kind": "process", "title": "Write the discounts process", "why": ["nowhere"]},
        {"kind": "magic", "title": "Anything", "why": ["m1"]},
    ]
}


class Proposed:
    def __init__(self, tmp_path: Path) -> None:
        self.server = Server(tmp_path)
        self.server.provider = Provider(PROPOSED)

    async def run(self) -> dict:
        args = BrainProposeArgs("acme", self.server.account(), "es")
        return await BrainProposing(self.server.tmp_path / "projects", self.server.sealing, self.server.transport).run(
            args
        )


async def test_only_proposals_that_stand_on_what_was_shown_are_kept(tmp_path: Path) -> None:
    proposed = Proposed(tmp_path)
    BrainMemory(proposed.server.store).add("unanswered", text="Who approves discounts?")

    result = await proposed.run()

    assert (result["called"], result["proposed"]) == (True, 1)
    kept = BrainProposals(proposed.server.store).all
    assert [(item["title"], item["state"]) for item in kept] == [("Discounts board", "open")]
    assert kept[0]["why"][0].startswith("memory:")
    sent = json.loads(proposed.server.provider.requests[0].content)["messages"][0]["content"]
    assert "m1 | " in sent
    assert "Who approves discounts?" in sent


async def test_the_same_proposal_is_never_made_twice(tmp_path: Path) -> None:
    proposed = Proposed(tmp_path)
    BrainMemory(proposed.server.store).add("unanswered", text="Who approves discounts?")
    await proposed.run()

    again = await proposed.run()

    assert again["proposed"] == 0
    assert len(BrainProposals(proposed.server.store).all) == 1


async def test_with_nothing_in_the_memory_the_model_is_not_asked(tmp_path: Path) -> None:
    proposed = Proposed(tmp_path)

    assert await proposed.run() == {"called": False, "proposed": 0}
    assert proposed.server.provider.requests == []


async def test_a_consultant_decides_a_proposal_and_it_is_read_back(tmp_path: Path) -> None:
    proposed = Proposed(tmp_path)
    BrainMemory(proposed.server.store).add("unanswered", text="Who approves discounts?")
    await proposed.run()
    no_docker: Any = None
    service = BrainService(no_docker, tmp_path / "projects")
    proposal_id = BrainProposals(proposed.server.store).all[0]["id"]

    decided = service.proposal(BrainProposalArgs("acme", proposal_id, "taken", "Ana"))

    assert (decided["state"], decided["decided_by"]) == ("taken", "Ana")
    assert service.read("acme", "proposals")["proposals"][0]["state"] == "taken"
    with pytest.raises(UnknownProposalError):
        service.proposal(BrainProposalArgs("acme", "nope", "dismissed", "Ana"))


def test_an_adoption_keeps_its_facts_and_a_process_needs_none() -> None:
    prompt = ProposePrompt([{"at": "t1", "kind": "fact_changed"}], [{"key": "q2c", "name": "Q2C"}], [], "es")

    adoption = prompt.clean(
        {"kind": "adopt", "title": "Adopt channel", "facts": ["field:sale.order.x_channel"], "why": ["m1"]}
    )
    process = prompt.clean({"kind": "process", "title": "Review", "facts": ["x"], "why": ["process:q2c"]})

    assert adoption is not None
    assert adoption["facts"] == ["field:sale.order.x_channel"]
    assert process is not None
    assert (process["facts"], process["why"]) == ([], ["process:q2c"])
