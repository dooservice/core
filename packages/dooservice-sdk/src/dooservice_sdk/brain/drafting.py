"""The AI drafting a project's processes from its facts, with the account the job brought.

The key is opened from its seal here, in memory, handed to the one request that needs it
and dropped with this object. Nothing but the facts goes into the question, and what comes
back is the processes and how many tokens they cost, never the key.
"""

from __future__ import annotations

from pathlib import Path

import httpx

from dooservice_protocol import BrainDraftArgs

from ..sealing import Sealing
from .errors import AiReplyError
from .index import BrainIndex
from .model_client import ModelClient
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
        account = args.account
        key = self.sealing.open(account.sealed_key)
        client = ModelClient(
            account.provider, account.model, key, account.base_url, self.transport, account.max_output_tokens
        )
        language = args.language or processes.language()
        prompt = DraftPrompt(facts, language)
        reply = await client.ask(prompt.system(), prompt.question(pending if processes.all else []))
        usage = {"model": reply.model, "input_tokens": reply.input_tokens, "output_tokens": reply.output_tokens}
        try:
            drafted = processes.apply_draft(prompt.parse(reply.text), language)
        except AiReplyError as error:
            return {"called": True, "drafted": 0, "error": str(error), "usage": usage}
        processes.save()
        BrainIndex(store).write()
        return {"called": True, "drafted": drafted, "usage": usage}
