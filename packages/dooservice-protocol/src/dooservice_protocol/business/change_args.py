"""The arguments of the jobs that change production, interview, and keep the library."""

from __future__ import annotations

import msgspec

from .flow import ApplyWhen
from .form import ProcessFormData
from .reading import ReadingResult
from .steps import ConfigStep, ExpectedConfig, SealedAiAccount


class ApplyArgs(msgspec.Struct):
    environment: str
    plan: list[ConfigStep]
    expected: list[ExpectedConfig] = msgspec.field(default_factory=list)


class UndoArgs(msgspec.Struct):
    environment: str
    plan: list[ConfigStep]


class InterviewAnswer(msgspec.Struct):
    field_path: str
    answer: str


class InterviewArgs(msgspec.Struct):
    form: ProcessFormData
    account: SealedAiAccount
    answers: list[InterviewAnswer] = msgspec.field(default_factory=list)
    language: str = ""


class TemplateArgs(msgspec.Struct):
    form: ProcessFormData
    account: SealedAiAccount
    language: str = ""


class CompareArgs(msgspec.Struct):
    template: ProcessFormData
    facts: ReadingResult
    account: SealedAiAccount
    language: str = ""


class ConfigureArgs(msgspec.Struct):
    """The assistant's key, sealed for this agent, and the platform's address, written
    into production's odoo.conf; an empty key takes both out."""

    environment: str
    url: str = ""
    sealed_key: str = ""
    apply_when: str = ApplyWhen.WINDOW
