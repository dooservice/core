"""The states of tickets, changes, cases and runs, and who speaks in a ticket."""

from __future__ import annotations

from enum import StrEnum


class TicketKind(StrEnum):
    QUESTION = "question"
    INCIDENT = "incident"
    CHANGE = "change"
    REPORT = "report"


class TicketState(StrEnum):
    OPEN = "open"
    RUNNING = "running"
    WAITING_CONSULTANT = "waiting_consultant"
    WAITING_USER = "waiting_user"
    RESOLVED = "resolved"
    CLOSED = "closed"


class ChangeStage(StrEnum):
    OPENED = "opened"
    UNDERSTOOD = "understood"
    PLAN = "plan"
    REHEARSAL = "rehearsal"
    TO_APPROVE = "to_approve"
    APPLIED = "applied"
    VERIFIED = "verified"
    CLOSED = "closed"
    REJECTED = "rejected"
    UNDONE = "undone"
    OUT_OF_SCOPE = "out_of_scope"


class MessageAuthor(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    CONSULTANT = "consultant"
    RESPONSIBLE = "responsible"
    SYSTEM = "system"


class ConfigAction(StrEnum):
    CREATE = "create"
    SET_VALUE = "set_value"
    ARCHIVE = "archive"
    RESTORE = "restore"


class CaseStepKind(StrEnum):
    CREATE = "create"
    CALL = "call"
    SET_VALUE = "set_value"
    CHECK = "check"


class RunCause(StrEnum):
    """Why a case ended as it did: it passed, its interpretation was wrong, Odoo answered
    something else, or the run itself broke."""

    PASSED = "passed"
    INTERPRETATION = "interpretation"
    RESULT = "result"
    ERROR = "error"


class RunTrigger(StrEnum):
    REVIEW = "review"
    CHANGE = "change"
    RETEST = "retest"
    MANUAL = "manual"


class AgentRole(StrEnum):
    """The personas the prompts speak as; they are not processes."""

    RECEPTION = "reception"
    CARTOGRAPHER = "cartographer"
    SUPPORT = "support"
    FUNCTIONAL = "functional"


class ApplyWhen(StrEnum):
    WINDOW = "window"
    NOW = "now"
