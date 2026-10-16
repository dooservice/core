"""The JSON a model was asked for, taken out of whatever it wrote around it and read as a struct.

An answer that is not the JSON asked for is asked for once more, with what was wrong; one
that still is not raises a clear error and spends nothing further.
"""

from __future__ import annotations

import json

import msgspec

from .constants import REPLY_RETRIES
from .errors import AiReplyError
from .lenient_shape import LenientShape
from .model_client import AiReply, ModelClient
from .platform_owned import PlatformOwned


class ReplyJson:
    @staticmethod
    def document(answer: str) -> dict:
        start, end = answer.find("{"), answer.rfind("}")
        if start < 0 or end <= start:
            raise AiReplyError("no JSON in the answer")
        try:
            document = json.loads(answer[start : end + 1])
        except ValueError as error:
            raise AiReplyError(str(error)) from error
        if not isinstance(document, dict):
            raise AiReplyError("the answer is not a JSON object")
        return document


class StructuredReply[T]:
    def __init__(self, client: ModelClient, shape: type[T]) -> None:
        self.client = client
        self.shape = shape
        self.replies: list[AiReply] = []

    def parse(self, text: str) -> T:
        try:
            document = LenientShape.of(PlatformOwned.dropped(ReplyJson.document(text)), self.shape)
            return msgspec.convert(document, self.shape, strict=False)
        except msgspec.ValidationError as error:
            raise AiReplyError(str(error)) from error

    async def ask(self, system: str, question: str) -> T:
        asked = question
        for attempt in range(REPLY_RETRIES + 1):
            reply = await self.client.ask(system, asked)
            self.replies.append(reply)
            try:
                return self.parse(reply.text)
            except AiReplyError as error:
                if attempt == REPLY_RETRIES:
                    raise AiReplyError(f"after {REPLY_RETRIES + 1} attempts, {error}") from error
                asked = f"{question}\n\nYour previous answer could not be read: {error}. Answer again with JSON only."
        raise AiReplyError("no attempt was made")

    @property
    def usage(self) -> dict[str, str | int]:
        return {
            "model": self.replies[-1].model if self.replies else self.client.model,
            "input_tokens": sum(reply.input_tokens for reply in self.replies),
            "output_tokens": sum(reply.output_tokens for reply in self.replies),
        }
