from __future__ import annotations

from dooservice_models import ExecResult

from .constants import SHOWN_OUTPUT


class ContainerOutput:
    """The end of what a one-shot container said: where its error is."""

    @staticmethod
    def tail(result: ExecResult) -> str:
        return result.output.strip()[-SHOWN_OUTPUT:]
