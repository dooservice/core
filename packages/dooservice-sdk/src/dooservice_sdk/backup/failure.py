"""What went wrong with a request to storage, in words somebody can act on.

A dropped connection prints as an empty string, which is how a full bucket once looked
like nothing at all in the log: "failed after 0 parts:". The type is always named, and
when the provider answered, its own code and message are quoted from what it sent.
"""

from __future__ import annotations

import httpx


class Failure:
    """Logged as it is: `%s` turns it into words only if the line is written."""

    def __init__(self, error: BaseException) -> None:
        self.error = error

    def __str__(self) -> str:
        if isinstance(self.error, httpx.HTTPStatusError):
            return f"HTTP {self.error.response.status_code} {self.provider_said(self.error.response.text)}".strip()
        text = str(self.error).strip()
        name = type(self.error).__name__
        return f"{name}: {text}" if text else name

    @classmethod
    def provider_said(cls, answer: str) -> str:
        """The `Code` and `Message` of an S3 error document, read as text rather than
        parsed: nothing else in it is wanted, and a body that is not one gives nothing."""
        return " ".join(part for part in (cls.element(answer, "Code"), cls.element(answer, "Message")) if part)

    @staticmethod
    def element(answer: str, name: str) -> str:
        _, opened, rest = answer.partition(f"<{name}>")
        content, closed, _ = rest.partition(f"</{name}>")
        return content.strip() if opened and closed else ""
