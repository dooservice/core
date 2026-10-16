"""What the Cartographer, Reception and Support answer, and what a rehearsal reports."""

from __future__ import annotations

import msgspec

from .form import ProcessFormData
from .steps import ProcessCase

Usage = dict[str, str | int]


class ProposeResult(msgspec.Struct):
    forms: list[ProcessFormData] = msgspec.field(default_factory=list)
    #: Processes the Cartographer wrote that cite no model holding records, by name.
    dropped: list[str] = msgspec.field(default_factory=list)
    #: The share of the company's activity each form carries, by its code, in percent.
    shares: dict[str, int] = msgspec.field(default_factory=dict)
    usage: Usage = msgspec.field(default_factory=dict)


class CasesResult(msgspec.Struct):
    cases: list[ProcessCase] = msgspec.field(default_factory=list)
    usage: Usage = msgspec.field(default_factory=dict)


class CaseRun(msgspec.Struct):
    key: str
    passed: bool
    cause: str
    step: int = 0
    detail: str = ""
    seconds: float = 0


class RunResult(msgspec.Struct):
    copy_at: str = ""
    applied: bool = False
    cases: list[CaseRun] = msgspec.field(default_factory=list)
    passed: int = 0
    failed: int = 0
    error: str = ""


class ClassifyResult(msgspec.Struct):
    kind: str
    level: int = 0
    process_code: str = ""
    step_order: int = 0
    duplicate_of_hint: str = ""
    usage: Usage = msgspec.field(default_factory=dict)


class AnswerSource(msgspec.Struct):
    process_code: str
    step_order: int
    title: str = ""


class Diagnosis(msgspec.Struct):
    checked: list[str] = msgspec.field(default_factory=list)
    flags: list[str] = msgspec.field(default_factory=list)


class AnswerResult(msgspec.Struct):
    text: str = ""
    sources: list[AnswerSource] = msgspec.field(default_factory=list)
    diagnosis: Diagnosis = msgspec.field(default_factory=Diagnosis)
    resolved_question: bool = False
    usage: Usage = msgspec.field(default_factory=dict)
