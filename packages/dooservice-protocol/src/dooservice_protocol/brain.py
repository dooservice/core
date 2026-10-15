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
    #: What the AI proposes to improve, from the memory and the processes.
    PROPOSALS = "proposals"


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
    #: Configuration that names how this company works: a journal, a plan, a follow-up level.
    SETTING = "setting"


class MemoryKind(StrEnum):
    DEPLOYMENT = "deployment"
    FACT_CHANGED = "fact_changed"
    DECISION = "decision"
    INCIDENT = "incident"
    NOTE = "note"
    #: A customer's question the reviewed processes could not answer, for a consultant to see.
    UNANSWERED = "unanswered"
    #: A request from the customer's Odoo that reached production, with who asked and who approved.
    REQUEST = "request"
    #: A customer's 👍 or 👎 on an answer, with the question it answered.
    FEEDBACK = "feedback"


class AnswerCardKind(StrEnum):
    """The pieces an answer may carry besides its text; the customer's Odoo draws only these."""

    CHOICE = "choice"
    MULTI = "multi"
    FIELD = "field"
    DRAFT = "draft"
    FLOW = "flow"
    CHART = "chart"
    TABLE = "table"


class ChartKind(StrEnum):
    BAR = "bar"
    LINE = "line"
    PIE = "pie"


class FieldKind(StrEnum):
    TEXT = "text"
    DATE = "date"
    NUMBER = "number"


class BrainRequestKind(StrEnum):
    """What a customer asks to be built, by how far it reaches: each kind is approved its own way."""

    #: Lists, boards, filters and reports: it only reads.
    VIEW = "view"
    #: Notices, scheduled tasks, new fields: it changes what happens on its own.
    AUTOMATE = "automate"
    #: New models, integrations, accounting or tax logic: never from the assistant.
    BUILD = "build"
    #: What somebody made by hand in Odoo, taken into a module as it is, `x_` names kept.
    ADOPT = "adopt"


class ProposalKind(StrEnum):
    """What the AI proposes: a process to review or write, something to build, or what to adopt."""

    PROCESS = "process"
    REQUEST = "request"
    ADOPT = "adopt"


class ProposalState(StrEnum):
    OPEN = "open"
    #: A consultant made a request of it.
    TAKEN = "taken"
    DISMISSED = "dismissed"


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


class AssistantConfigureArgs(msgspec.Struct):
    """The assistant's key and the platform's address, written into production's odoo.conf.

    `sealed_key` is sealed for this agent; empty, both options are taken out. Odoo reads
    odoo.conf when it starts: `apply_now` restarts production for it, otherwise the next
    deploy does.
    """

    project_name: str
    sealed_key: str = ""
    url: str = ""
    apply_now: bool = False


class BrainBuildArgs(msgspec.Struct):
    """One request built as a module in a development environment, never on real data.

    The AI writes and tests the module on a scratch database with the project's modules
    and no records; the platform then installs it on the environment's own database and
    reports only counts back. What is built is committed on `branch`, for `code.publish`.
    `review_comment` is what a consultant asked to change, when it is built again.
    """

    project_name: str
    environment_id: str
    request_id: str
    number: int
    title: str
    summary: str
    text: str
    kind: str
    model: str
    account: SealedAiAccount
    branch: str
    language: str = ""
    review_comment: str = ""
    #: For `adopt`: the ids of the hand-made facts to take into the module, `field:sale.order.x_channel`.
    facts: list[str] = msgspec.field(default_factory=list)


class BrainBuildCheck(msgspec.Struct):
    name: str
    passed: bool
    detail: str = ""


class SecretSign(StrEnum):
    """What made a line of copied code look like it holds a secret; the value itself never travels."""

    #: A word such as password, passwd, secret, token, api_key, apikey, bearer or authorization.
    KEYWORD = "keyword"
    #: An address with a user and a password in it, `https://user:pass@host`.
    URL_CREDENTIALS = "url_credentials"
    #: A long string of letters and digits that reads like a key.
    RANDOM_STRING = "random_string"


class BrainSecretHint(msgspec.Struct):
    """Where hand-made code copied into a module may hold a secret: the fact and the line, never the value."""

    record: str
    line: int
    sign: str


class BrainBuildResult(msgspec.Struct):
    """What `brain.build` answers: `ready` with its commit, or `failed` with why.

    `counts` are records per model the new screens show on the environment's database,
    the only thing of its data that leaves it. `changes` says what was done, in the
    request's language. `usage` is the model's tokens, as every call that spends.
    """

    state: str
    branch: str = ""
    commit: str = ""
    module: str = ""
    checks: list[BrainBuildCheck] = msgspec.field(default_factory=list)
    counts: dict[str, int] = msgspec.field(default_factory=dict)
    changes: str = ""
    error: str = ""
    usage: dict[str, object] = msgspec.field(default_factory=dict)
    #: Lines of the hand-made code an `adopt` copied as it is that look like a secret.
    secret_hints: list[BrainSecretHint] = msgspec.field(default_factory=list)


class BrainProposeArgs(msgspec.Struct):
    """The AI reads the memory and the processes and proposes what to improve; nothing is built.

    What it reads is what a consultant sees: unanswered questions, requests, hand-made
    changes and processes. Proposals already open, taken or dismissed are not repeated.
    """

    project_name: str
    account: SealedAiAccount
    language: str = ""


class BrainProposalArgs(msgspec.Struct):
    """A consultant's decision on one proposal: taken into a request, or dismissed."""

    project_name: str
    proposal_id: str
    state: str
    author: str
