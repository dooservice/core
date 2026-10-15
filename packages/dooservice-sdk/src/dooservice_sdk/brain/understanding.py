"""A customer's request read back to them before it is sent: what, of what kind, over which model.

How many records it would show is the model's count from the last reading, about as
many as there are; the request text is the only thing the model sees from the customer.
"""

from __future__ import annotations

from pathlib import Path

import httpx

from dooservice_protocol import BrainUnderstandArgs

from ..sealing import Sealing
from .errors import AiReplyError
from .opened_account import OpenedAccount
from .reviewed import ReviewedProcesses
from .store import BrainStore
from .understand_prompt import UnderstandPrompt


class RequestUnderstanding:
    def __init__(self, projects_dir: Path, sealing: Sealing, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.projects_dir = projects_dir
        self.sealing = sealing
        self.transport = transport

    async def run(self, args: BrainUnderstandArgs) -> dict:
        store = BrainStore(self.projects_dir, args.project_name)
        reviewed = ReviewedProcesses(store)
        facts = store.read(store.facts).get("facts", {})
        names = [str(process.get("name", "")) for process in reviewed.all()]
        prompt = UnderstandPrompt(facts, names, args.language or reviewed.language(), args.screen_model)
        client = OpenedAccount.client(args.account, self.sealing, self.transport)
        reply = await client.ask(prompt.system(), prompt.question(args.text))
        usage = OpenedAccount.usage(reply)
        try:
            return {"called": True, **prompt.parse(reply.text), "usage": usage}
        except AiReplyError as error:
            return {"called": True, "error": str(error), "usage": usage}
