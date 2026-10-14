"""A model provider and a server for the drafting tests: the key sealed as the orchestrator seals it."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import httpx
import nacl.public

from dooservice_protocol import BrainDraftArgs, SealedAiAccount
from dooservice_sdk.brain import ProcessDrafting
from dooservice_sdk.brain.store import BrainStore
from dooservice_sdk.sealing import Sealing

KEY = "sk-ant-test-key-that-must-stay-in-memory"
ANSWER = {
    "processes": [
        {
            "key": "quote-to-cash",
            "name": "Quote to cash",
            "areas": ["Sales"],
            "summary": "",
            "steps": [{"title": "Sell", "text": "", "facts": ["module:sale", "module:invented"]}],
        }
    ]
}


class Provider:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(
            200,
            json={
                "model": "claude-haiku-5-5",
                "stop_reason": "end_turn",
                "content": [{"type": "text", "text": json.dumps(ANSWER)}],
                "usage": {"input_tokens": 900, "output_tokens": 300},
            },
        )


class Server:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.sealing = Sealing(tmp_path / "data")
        self.store = BrainStore(tmp_path / "projects", "acme")
        self.provider = Provider()

    def args(self, only_changed: bool = True, max_output_tokens: int = 0) -> BrainDraftArgs:
        public = nacl.public.PublicKey(base64.b64decode(self.sealing.public()))
        sealed = base64.b64encode(nacl.public.SealedBox(public).encrypt(KEY.encode())).decode()
        account = SealedAiAccount("anthropic", "claude-haiku-5-5", sealed, max_output_tokens=max_output_tokens)
        return BrainDraftArgs(project_name="acme", account=account, language="es", only_changed=only_changed)

    async def draft(self, only_changed: bool = True, max_output_tokens: int = 0) -> dict:
        drafting = ProcessDrafting(self.tmp_path / "projects", self.sealing, httpx.MockTransport(self.provider.answer))
        return await drafting.run(self.args(only_changed, max_output_tokens))
