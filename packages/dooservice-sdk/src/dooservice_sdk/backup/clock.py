"""How long each step of a backup took.

A backup that "takes too long" says nothing about where the time goes. Each step is
timed and the figures go with the job that made it and into the agent's log, so a slow
night can be told apart: the dump, the files, or the upload.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import time


class StepClock:
    def __init__(self) -> None:
        self.steps: dict[str, float] = {}

    @contextmanager
    def step(self, name: str) -> Iterator[None]:
        started = time.monotonic()
        try:
            yield
        finally:
            self.steps[name] = round(self.steps.get(name, 0.0) + time.monotonic() - started, 1)

    def summary(self) -> str:
        return ", ".join(f"{name} {seconds:.1f}s" for name, seconds in self.steps.items())
