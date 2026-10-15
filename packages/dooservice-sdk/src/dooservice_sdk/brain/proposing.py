"""The AI proposing what to improve, with the account the job brought; nothing is built.

It reads what a consultant reads in the memory and the processes. With nothing there
to stand on, the model is not asked and nothing is spent.
"""

from __future__ import annotations

from pathlib import Path

import httpx

from dooservice_protocol import BrainProposeArgs

from ..sealing import Sealing
from .constants import PROPOSE_MEMORY_KINDS, PROPOSE_MEMORY_SHOWN
from .errors import AiReplyError
from .memory import BrainMemory
from .opened_account import OpenedAccount
from .processes import BrainProcesses
from .proposals import BrainProposals
from .propose_prompt import ProposePrompt
from .store import BrainStore


class BrainProposing:
    def __init__(self, projects_dir: Path, sealing: Sealing, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.projects_dir = projects_dir
        self.sealing = sealing
        self.transport = transport

    async def run(self, args: BrainProposeArgs) -> dict:
        store = BrainStore(self.projects_dir, args.project_name)
        entries = [
            entry
            for entry in BrainMemory(store).entries(newest_first=False)
            if entry.get("kind") in PROPOSE_MEMORY_KINDS
        ]
        memory = entries[-PROPOSE_MEMORY_SHOWN:]
        if not memory:
            return {"called": False, "proposed": 0}
        processes = BrainProcesses(store)
        proposals = BrainProposals(store)
        prompt = ProposePrompt(memory, processes.all, proposals.all, args.language or processes.language())
        client = OpenedAccount.client(args.account, self.sealing, self.transport)
        reply = await client.ask(prompt.system(), prompt.question())
        usage = OpenedAccount.usage(reply)
        try:
            proposed = proposals.add(prompt.parse(reply.text))
        except AiReplyError as error:
            return {"called": True, "proposed": 0, "error": str(error), "usage": usage}
        proposals.save()
        return {"called": True, "proposed": proposed, "usage": usage}
