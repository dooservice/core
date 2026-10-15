"""What a build answers, put together as its steps go: each check, then ready or failed."""

from __future__ import annotations

import msgspec

from dooservice_protocol import BrainBuildCheck, BrainBuildResult

from .session import StepResult

READY, FAILED = "ready", "failed"


class BuildOutcome:
    def __init__(self, branch: str, module: str) -> None:
        self.result = BrainBuildResult(state=FAILED, branch=branch, module=module)

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.result.checks)

    def check(self, name: str, step: StepResult) -> bool:
        self.result.checks.append(BrainBuildCheck(name, step.passed, "" if step.passed else step.tail))
        return step.passed

    def fail(self, error: str) -> dict:
        self.result.state = FAILED
        self.result.error = error
        return self.answer()

    def ready(self, commit: str, counts: dict[str, int]) -> dict:
        self.result.state = READY
        self.result.commit = commit
        self.result.counts = counts
        return self.answer()

    def written_by(self, report: dict) -> None:
        self.result.changes = str(report.get("changes") or "")
        self.result.usage = {
            "model": str(report.get("model") or ""),
            "input_tokens": int(report.get("input_tokens") or 0),
            "output_tokens": int(report.get("output_tokens") or 0),
        }

    def answer(self) -> dict:
        return msgspec.to_builtins(self.result)
