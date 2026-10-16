"""The arguments of each business job. `environment` is always the environment's id."""

from __future__ import annotations

import msgspec

from .context import FormSummary, TicketContext
from .form import ProcessFormData
from .reading import ReadingResult
from .steps import ConfigStep, SealedAiAccount


class ReadingArgs(msgspec.Struct):
    environment: str
    reason: str = "manual"


class ProposeArgs(msgspec.Struct):
    facts: ReadingResult
    account: SealedAiAccount
    language: str = ""


class CasesArgs(msgspec.Struct):
    form: ProcessFormData
    account: SealedAiAccount
    language: str = ""


class RunArgs(msgspec.Struct):
    """Rehearse the cases of a form on the environment's test copy, after applying a plan
    when one comes. `refresh_copy` makes the copy again whatever its age."""

    environment: str
    form: ProcessFormData
    case_keys: list[str] = msgspec.field(default_factory=list)
    config_plan: list[ConfigStep] | None = None
    refresh_copy: bool = False


class ClassifyArgs(msgspec.Struct):
    context: TicketContext
    account: SealedAiAccount
    forms_index: list[FormSummary] = msgspec.field(default_factory=list)
    open_tickets_titles: list[str] = msgspec.field(default_factory=list)


class AnswerArgs(msgspec.Struct):
    """`record_ref` is `model,id` of the record the ticket was opened from: the agent reads
    its shape through the bridge and the AI sees that shape, never the reference."""

    context: TicketContext
    account: SealedAiAccount
    environment: str = ""
    record_ref: str = ""


class UnderstandArgs(msgspec.Struct):
    context: TicketContext
    account: SealedAiAccount


class PlanArgs(msgspec.Struct):
    context: TicketContext
    form: ProcessFormData
    facts: ReadingResult
    account: SealedAiAccount
    environment: str = ""
