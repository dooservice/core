"""The JSON object a model was asked to answer with, taken out of whatever it wrote around it."""

from __future__ import annotations

import json

from .errors import AiReplyError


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
