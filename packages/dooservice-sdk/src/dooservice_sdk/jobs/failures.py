"""A job's or a query's error, as the agent reports it."""

from __future__ import annotations

from dooservice_protocol import Failure

from .constants import FOREIGN_FAILURES


class JobFailures:
    """Names an error for the panel: by its own code, or by the table of foreign ones."""

    @staticmethod
    def of(error: BaseException) -> Failure:
        failure = Failure.of(error)
        if failure.code:
            return failure
        for kind, code in FOREIGN_FAILURES:
            if isinstance(error, kind):
                return Failure(detail=failure.detail, code=code)
        return failure
