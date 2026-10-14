"""One question to the model of an AI account, asked from this server.

Plain HTTP to the provider's own API: Anthropic's Messages API, or the chat completions
API OpenAI and every service compatible with it speak. The key arrives opened in memory
and is only ever a header of the request; it is not logged and not written anywhere.
"""

from __future__ import annotations

import httpx
import msgspec

from dooservice_protocol import AiProvider

from .constants import (
    ANTHROPIC_URL,
    ANTHROPIC_VERSION,
    MAX_OUTPUT_TOKENS,
    MODEL_TIMEOUT_SECONDS,
    OPENAI_URL,
    PROVIDER_ERROR_SHOWN,
)
from .errors import AiReplyError


class AiReply(msgspec.Struct, frozen=True):
    text: str
    model: str
    input_tokens: int
    output_tokens: int


class ModelClient:
    def __init__(
        self,
        provider: str,
        model: str,
        key: str,
        base_url: str = "",
        transport: httpx.AsyncBaseTransport | None = None,
        max_output_tokens: int = 0,
    ) -> None:
        self.provider = AiProvider(provider)
        self.model = model
        self.key = key
        self.base_url = base_url.rstrip("/")
        self.transport = transport
        self.max_output_tokens = max_output_tokens or MAX_OUTPUT_TOKENS

    async def ask(self, system: str, question: str) -> AiReply:
        async with httpx.AsyncClient(timeout=MODEL_TIMEOUT_SECONDS, transport=self.transport) as client:
            if self.provider is AiProvider.ANTHROPIC:
                response = await client.post(
                    f"{self.base_url or ANTHROPIC_URL}/v1/messages",
                    headers={"x-api-key": self.key, "anthropic-version": ANTHROPIC_VERSION},
                    json={
                        "model": self.model,
                        "max_tokens": self.max_output_tokens,
                        "system": system,
                        "messages": [{"role": "user", "content": question}],
                    },
                )
            else:
                response = await client.post(
                    f"{self.base_url or OPENAI_URL}/chat/completions",
                    headers={"authorization": f"Bearer {self.key}"},
                    json={
                        "model": self.model,
                        "max_tokens": self.max_output_tokens,
                        "messages": [{"role": "system", "content": system}, {"role": "user", "content": question}],
                    },
                )
        if response.status_code >= 400:
            raise AiReplyError(
                f"{self.provider} answered {response.status_code}: {response.text[:PROVIDER_ERROR_SHOWN]}"
            )
        return self.read(response.json())

    def read(self, body: dict) -> AiReply:
        if self.provider is AiProvider.ANTHROPIC:
            if body.get("stop_reason") == "refusal":
                raise AiReplyError("the model declined to answer")
            text = "".join(block.get("text", "") for block in body.get("content", []) if block.get("type") == "text")
            usage = body.get("usage", {})
            return AiReply(
                text,
                str(body.get("model", self.model)),
                int(usage.get("input_tokens", 0)),
                int(usage.get("output_tokens", 0)),
            )
        choices = body.get("choices") or [{}]
        usage = body.get("usage", {})
        return AiReply(
            str(choices[0].get("message", {}).get("content") or ""),
            str(body.get("model", self.model)),
            int(usage.get("prompt_tokens", 0)),
            int(usage.get("completion_tokens", 0)),
        )
