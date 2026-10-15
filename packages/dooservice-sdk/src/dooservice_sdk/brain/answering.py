"""A customer's question answered on this server, from the reviewed processes alone.

With nothing reviewed the model is not asked: the customer is told, and nothing is spent.
A question the processes could not answer is written to the memory, so a consultant sees
what is missing; it stays on this server like the rest of the brain.
"""

from __future__ import annotations

from pathlib import Path

import httpx

from dooservice_protocol import HISTORY_TURNS_MAX, NOTE_MAX_CHARACTERS, BrainAskArgs, MemoryKind

from ..sealing import Sealing
from .ask_prompt import AskPrompt
from .chartable import ChartableModels
from .errors import AiReplyError
from .index import BrainIndex
from .memory import BrainMemory
from .opened_account import OpenedAccount
from .reviewed import ReviewedProcesses
from .screens import ScreenName
from .store import BrainStore


class BrainAnswering:
    def __init__(self, projects_dir: Path, sealing: Sealing, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.projects_dir = projects_dir
        self.sealing = sealing
        self.transport = transport

    async def run(self, args: BrainAskArgs) -> dict:
        store = BrainStore(self.projects_dir, args.project_name)
        reviewed = ReviewedProcesses(store)
        processes = [ReviewedProcesses.shown(process) for process in reviewed.about_first(args.screen_model)]
        if not processes:
            return {"called": False, "found": False, "answer": "", "sources": [], "suggest_request": False, "cards": []}
        prompt = AskPrompt(
            processes,
            args.language or reviewed.language(),
            ScreenName(store).of(args.screen_model),
            ChartableModels.of(store),
        )
        client = OpenedAccount.client(args.account, self.sealing, self.transport)
        reply = await client.ask(prompt.system(), prompt.question(args.question, args.history[-HISTORY_TURNS_MAX:]))
        usage = OpenedAccount.usage(reply)
        try:
            answered = prompt.parse(reply.text)
        except AiReplyError as error:
            return {"called": True, "found": False, "error": str(error), "usage": usage}
        if not answered["found"]:
            BrainMemory(store).add(MemoryKind.UNANSWERED, text=args.question.strip()[:NOTE_MAX_CHARACTERS])
            BrainIndex(store).write()
        return {"called": True, **answered, "usage": usage}
