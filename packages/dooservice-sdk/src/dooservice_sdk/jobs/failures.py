"""A job's or a query's error, as the agent reports it."""

from __future__ import annotations

from dooservice_git.errors import GitdFailure

from dooservice_protocol import Failure, FailureCode

from .constants import FOREIGN_FAILURES


class JobFailures:
    """Names an error for the panel: by its own code, or by the table of foreign ones."""

    @staticmethod
    def of(error: BaseException) -> Failure:
        failure = Failure.of(error)
        if failure.code:
            return failure
        if isinstance(error, GitdFailure) and error.keys:
            return Failure(
                detail=failure.detail, code=FailureCode.GIT_CONFIG_REFUSED, params={"keys": ", ".join(error.keys)}
            )
        for kind, code in FOREIGN_FAILURES:
            if isinstance(error, kind):
                return Failure(detail=failure.detail, code=code)
        return failure
