"""What a case turn is asked with, and what it answers back.

Two channels, and they are deliberately different. The orchestrator asks for a turn over
NATS and the agent publishes what happens on the case's own subject, so a browser can
follow it and somebody who arrives late reads the same thing from the stored thread.

Between the agent and the runner there is a second, smaller channel: the runner asks for
a tool and the agent answers with its result. The runner never reaches a database, a
Docker socket or an Odoo — it talks to a model and asks for verbs, and everything it is
given has already been masked on the way through.
"""

from __future__ import annotations

from enum import StrEnum

import msgspec


class CaseEventType(StrEnum):
    STARTED = "started"
    MESSAGE = "message"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    FINDING = "finding"
    USAGE = "usage"
    AWAITING = "awaiting"
    ERROR = "error"
    DONE = "done"


class RuleBundle(msgspec.Struct):
    """The documents a turn works under, as text, with where each came from.

    Sent with the turn rather than fetched by the runner: they are a handful of small
    files, the runner has no database to read them from, and a case that cites the
    version it followed has to be handed exactly that version.
    """

    scope: str
    path: str
    commit: str
    content: str


class CaseContext(msgspec.Struct):
    """What the runner is told about where it is working, in business words."""

    project: str = ""
    environment: str = ""
    odoo_version: str = ""
    language: str = "es"
    area: str = ""


class AiCaseTurnArgs(msgspec.Struct):
    """One question of one case, answered by a runner started for it and removed after.

    The key travels with the turn and is never written down on the way: it reaches the
    runner as an environment variable of a container that lives as long as the answer.
    """

    case_id: str
    question: str
    environment_id: str
    provider: str = "anthropic"
    model: str = ""
    api_key: str = ""
    budget_microusd: int = 0
    rules: list[RuleBundle] = msgspec.field(default_factory=list)
    context: CaseContext = msgspec.field(default_factory=CaseContext)


class ScriptDraftArgs(msgspec.Struct):
    """Ask the model to write the test script of a pass, and nothing else.

    No tools and no database: the operations and what they were for are enough to write
    what would prove them, and the runner is still the only process that talks to a
    provider.
    """

    provider:   str = "anthropic"
    model:      str = ""
    api_key:    str = ""
    criteria:   str = ""
    operations: list[dict] = msgspec.field(default_factory=list)


class CaseEvent(msgspec.Struct, omit_defaults=True):
    """One line of what happened, as the browser and the thread both read it."""

    type: CaseEventType
    seq: int = 0
    text: str = ""
    tool: str = ""
    arguments: dict = msgspec.field(default_factory=dict)
    refs: list[dict] = msgspec.field(default_factory=list)
    detail: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_microusd: int = 0


class ToolRequest(msgspec.Struct):
    """The runner asking for a verb, by the name the model called it."""

    id: int
    tool: str
    arguments: dict = msgspec.field(default_factory=dict)


class ToolAnswer(msgspec.Struct):
    """What the agent got back, already masked, or why it could not."""

    id: int
    ok: bool = True
    result: dict = msgspec.field(default_factory=dict)
    error: str = ""
