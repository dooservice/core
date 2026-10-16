"""What the Functional answers, what an applied change reports, and the library's results."""

from __future__ import annotations

import msgspec

from .form import ProcessFormData
from .results import RunResult, Usage
from .steps import ConfigStep, ProcessCase


class UnderstandResult(msgspec.Struct):
    summary: str = ""
    affects_count: int = 0
    process_code: str = ""
    needs_plan_approval: bool = False
    usage: Usage = msgspec.field(default_factory=dict)


class PlanResult(msgspec.Struct):
    steps: list[ConfigStep] = msgspec.field(default_factory=list)
    new_case: ProcessCase | None = None
    needs_dev: bool = False
    usage: Usage = msgspec.field(default_factory=dict)


class RehearsalResult(msgspec.Struct):
    copy_ready: bool = False
    applied: bool = False
    run: RunResult = msgspec.field(default_factory=RunResult)
    corrections: int = 0
    cost_micro_usd: int = 0


class ApplyResult(msgspec.Struct):
    """`checked` False: production moved since the rehearsal and nothing was applied."""

    checked: bool = False
    backup_ref: str | None = None
    applied: bool = False
    verified: bool = False
    failed_step: int | None = None
    detail: str = ""


class InterviewResult(msgspec.Struct):
    question: str = ""
    section: str = ""
    field_path: str = ""
    done: bool = False
    usage: Usage = msgspec.field(default_factory=dict)


class TemplateResult(msgspec.Struct):
    form: ProcessFormData
    replaced: list[str] = msgspec.field(default_factory=list)
    usage: Usage = msgspec.field(default_factory=dict)


class CompareResult(msgspec.Struct):
    fits: list[str] = msgspec.field(default_factory=list)
    configure: list[str] = msgspec.field(default_factory=list)
    development: list[str] = msgspec.field(default_factory=list)
    usage: Usage = msgspec.field(default_factory=dict)


class ConfigureResult(msgspec.Struct):
    written: bool = False
    restarted: bool = False
    restart_pending: bool = False
