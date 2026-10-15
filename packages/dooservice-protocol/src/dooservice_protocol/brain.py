"""What the orchestrator asks of a project's brain, and what an AI account looks like on the wire.

The brain lives on the project's server: the orchestrator never keeps it, it asks for it.
An AI account travels with the one job that needs it, its key sealed for that agent, and
is opened in memory there and nowhere else.
"""

from __future__ import annotations

from enum import StrEnum

import msgspec


class AiProvider(StrEnum):
    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    OPENAI_COMPATIBLE = "openai_compatible"


class AiTask(StrEnum):
    """What a call to a model is for, each with the model it is configured to use."""

    ASK = "ask"
    DRAFT = "draft"
    BUILD = "build"


class BrainPart(StrEnum):
    SUMMARY = "summary"
    FACTS = "facts"
    CHANGES = "changes"
    PROCESSES = "processes"
    MEMORY = "memory"


class ProcessState(StrEnum):
    """Where a process of the brain is: drafted by the AI, reviewed by a consultant, or changed since."""

    DRAFT = "draft"
    REVIEWED = "reviewed"
    #: Reviewed, but a fact it stands on changed: it waits for another review.
    STALE = "stale"


class FactKind(StrEnum):
    """What one fact of the brain is about; the first part of its id, `field:sale.order.channel`."""

    MODULE = "module"
    MODEL = "model"
    FIELD = "field"
    AUTOMATION = "automation"
    CRON = "cron"
    ACTION = "action"
    GROUP = "group"
    RULE = "rule"
    COMPANY = "company"
    INTEGRATION = "integration"
    CODE = "code"


class MemoryKind(StrEnum):
    DEPLOYMENT = "deployment"
    FACT_CHANGED = "fact_changed"
    DECISION = "decision"
    INCIDENT = "incident"
    NOTE = "note"
    #: A customer's question the reviewed processes could not answer, for a consultant to see.
    UNANSWERED = "unanswered"


class BrainRequestKind(StrEnum):
    """What a customer asks to be built, by how far it reaches: each kind is approved its own way."""

    #: Lists, boards, filters and reports: it only reads.
    VIEW = "view"
    #: Notices, scheduled tasks, new fields: it changes what happens on its own.
    AUTOMATE = "automate"
    #: New models, integrations, accounting or tax logic: never from the assistant.
    BUILD = "build"


class BrainTurnRole(StrEnum):
    CUSTOMER = "customer"
    ASSISTANT = "assistant"


class SealedAiAccount(msgspec.Struct, frozen=True):
    """The account a model is asked with: its key sealed for the agent that will use it.

    `max_output_tokens` is the most one answer may write, chosen per task by the
    orchestrator so no single call can run up the bill; 0, from an older orchestrator,
    leaves the agent's own ceiling.
    """

    provider: str
    model: str
    sealed_key: str
    base_url: str = ""
    max_output_tokens: int = 0


class BrainFactsArgs(msgspec.Struct):
    project_name: str
    reason: str = "manual"


class BrainReadArgs(msgspec.Struct):
    project_name: str
    part: str = BrainPart.SUMMARY


class BrainDraftArgs(msgspec.Struct):
    """Draft the processes whose facts changed, or every one when `only_changed` is off.

    Without a `language` the processes are written in the one they already are in.
    """

    project_name: str
    account: SealedAiAccount
    language: str = ""
    only_changed: bool = True


class BrainStepEdit(msgspec.Struct):
    title: str
    text: str
    facts: list[str] = msgspec.field(default_factory=list)


class BrainReviewArgs(msgspec.Struct):
    """A consultant's review of one process: approve it as it is, or with edited steps."""

    project_name: str
    process_key: str
    reviewer: str
    name: str = ""
    steps: list[BrainStepEdit] | None = None


class BrainNoteArgs(msgspec.Struct):
    project_name: str
    text: str
    author: str
    kind: str = MemoryKind.NOTE


class BrainTurn(msgspec.Struct):
    """One earlier turn of a conversation, kept by the customer's Odoo and sent back with the next question."""

    role: str
    text: str


class BrainAskArgs(msgspec.Struct):
    """A customer's question, answered from the reviewed processes only.

    `screen_model` is the Odoo model of the screen the question was asked from, so the
    processes about it come first; empty from anywhere else.
    """

    project_name: str
    account: SealedAiAccount
    question: str
    language: str = ""
    screen_model: str = ""
    history: list[BrainTurn] = msgspec.field(default_factory=list)


class BrainUnderstandArgs(msgspec.Struct):
    """What a customer asked for, read back to them before it is sent: what, of what kind, over which model."""

    project_name: str
    account: SealedAiAccount
    text: str
    language: str = ""
    screen_model: str = ""
