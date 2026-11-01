from __future__ import annotations

from dooservice_protocol import FailureCode, ReportedError


class UnknownJobKindError(ReportedError):
    """Asked of an agent too old to know the job: the panel says to update it."""

    code = FailureCode.UNKNOWN_JOB_KIND

    def __init__(self, kind: str) -> None:
        super().__init__(f"No handler registered for job kind '{kind}'", {"kind": kind})
