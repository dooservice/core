"""The client of the account a job brought, its key opened from the seal here and kept in memory."""

from __future__ import annotations

import httpx

from dooservice_protocol import SealedAiAccount

from ..sealing import Sealing
from .model_client import AiReply, ModelClient


class OpenedAccount:
    @staticmethod
    def client(
        account: SealedAiAccount, sealing: Sealing, transport: httpx.AsyncBaseTransport | None = None
    ) -> ModelClient:
        key = sealing.open(account.sealed_key)
        return ModelClient(account.provider, account.model, key, account.base_url, transport, account.max_output_tokens)

    @staticmethod
    def usage(reply: AiReply) -> dict:
        return {"model": reply.model, "input_tokens": reply.input_tokens, "output_tokens": reply.output_tokens}
