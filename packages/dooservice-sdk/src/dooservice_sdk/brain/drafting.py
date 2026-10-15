"""The AI drafting a project's processes from its facts, with the account the job brought.

The key is opened from its seal here, in memory, handed to the one request that needs it
and dropped with this object. Nothing but the facts goes into the question, and what comes
back is the processes and how many tokens they cost, never the key.
"""

from __future__ import annotations

from pathlib import Path

import httpx

from dooservice_protocol import BrainDraftArgs, ProcessState

from ..sealing import Sealing
from .errors import AiReplyError
from .index import BrainIndex
from .opened_account import OpenedAccount
from .processes import BrainProcesses
from .prompt import DraftPrompt
from .store import BrainStore


class ProcessDrafting:
    def __init__(self, projects_dir: Path, sealing: Sealing, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.projects_dir = projects_dir
        self.sealing = sealing
        self.transport = transport

    async def run(self, args: BrainDraftArgs) -> dict:
        store = BrainStore(self.projects_dir, args.project_name)
        facts = store.read(store.facts).get("facts", {})
        processes = BrainProcesses(store)
        pending = processes.pending(args.only_changed)
        if not facts or (args.only_changed and processes.all and not pending):
            return {"called": False, "drafted": 0}
        client = OpenedAccount.client(args.account, self.sealing, self.transport)
        language = args.language or processes.language()
        prompt = DraftPrompt(facts, language)
        redraft = pending if args.only_changed else [p for p in processes.all if p.get("state") != ProcessState.DRAFT]
        reply = await client.ask(prompt.system(), prompt.question(redraft, only=args.only_changed))
        usage = OpenedAccount.usage(reply)
        try:
            parsed = prompt.parse(reply.text)
            drafted = processes.apply_draft(parsed, language)
        except AiReplyError as error:
            return {"called": True, "drafted": 0, "error": str(error), "usage": usage}
        if not args.only_changed:
            processes.forget_drafts_except({process["key"] for process in parsed})
        processes.save()
        BrainIndex(store).write()
        return {"called": True, "drafted": drafted, "usage": usage}
