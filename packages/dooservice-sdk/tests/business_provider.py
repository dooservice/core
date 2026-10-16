"""A model provider for the agents' tests: the key sealed as the orchestrator seals it, the
answer scripted, every request kept so a test can read what the model was shown."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import httpx
import nacl.public

from dooservice_protocol import SealedAiAccount
from dooservice_sdk.sealing import Sealing

KEY = "sk-ant-test-key-that-must-stay-in-memory"


class Provider:
    def __init__(self, *answers: dict | str) -> None:
        self.requests: list[httpx.Request] = []
        self.answers = list(answers)

    def shown(self, index: int = 0) -> dict:
        """What the model was told in one request: its system text and its question."""
        body = json.loads(self.requests[index].content)
        return {"system": body["system"], "question": body["messages"][0]["content"]}

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        answered = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        text = answered if isinstance(answered, str) else json.dumps(answered)
        return httpx.Response(
            200,
            json={
                "model": "claude-haiku-5-5",
                "stop_reason": "end_turn",
                "content": [{"type": "text", "text": text}],
                "usage": {"input_tokens": 900, "output_tokens": 300},
            },
        )

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.answer)


class SealedKeys:
    def __init__(self, tmp_path: Path) -> None:
        self.sealing = Sealing(tmp_path / "data")

    def account(self, max_output_tokens: int = 0) -> SealedAiAccount:
        public = nacl.public.PublicKey(base64.b64decode(self.sealing.public()))
        sealed = base64.b64encode(nacl.public.SealedBox(public).encrypt(KEY.encode())).decode()
        return SealedAiAccount("anthropic", "claude-haiku-5-5", sealed, max_output_tokens=max_output_tokens)
