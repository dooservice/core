"""What an agent says about an AI case while it works on it.

A case is a piece of functional implementation work on one environment — setting up a
company, a localization, a flow — worked by an agent such as the Implementer with a
runner the agent starts next to that environment. Everything the runner reads stays on
that server; what leaves it is the text of the case with personal data already replaced by
placeholders, the configuration plan it proposes, and references to the records it rests
on. A browser that is allowed to see the case asks the agent itself to put the real values
back, on a subject the orchestrator is not granted.
"""

from __future__ import annotations

from enum import StrEnum

import msgspec


class AiAgent(StrEnum):
    """Who works a case. Each agent is instructions, tools and a risk policy; more roles come later."""

    IMPLEMENTER = "implementer"


class AiProvider(StrEnum):
    ANTHROPIC = "anthropic"
    OPENAI    = "openai"


class ModelPrice(msgspec.Struct, frozen=True):
    """US dollars per million tokens. A cache write the provider does not charge for costs `input`."""

    input:       float
    output:      float
    cache_read:  float
    cache_write: float


class MaskStrategy(StrEnum):
    PLACEHOLDER = "placeholder"
    DROP        = "drop"


class MaskRule(msgspec.Struct, frozen=True):
    """Which fields of one Odoo model never reach the model provider as they are.

    `placeholder` swaps each distinct value for a stable token such as `«EMAIL_3»`, so the
    model can still tell two customers apart; `drop` removes the field from the result.
    """

    model:    str
    fields:   tuple[str, ...]
    strategy: MaskStrategy = MaskStrategy.PLACEHOLDER


class CaseEventType(StrEnum):
    STARTED   = "started"
    TEXT      = "text"
    TOOL_CALL = "tool_call"
    EVIDENCE  = "evidence"
    PLAN      = "plan"
    USAGE     = "usage"
    AWAITING  = "awaiting"
    STOPPED   = "stopped"
    ERROR     = "error"


class CaseEvent(msgspec.Struct, omit_defaults=True):
    """Agent to browser and orchestrator, one per step of a turn.

    `seq` grows for the life of the case, across turns and runner restarts, so the
    orchestrator can store each event once however many times it hears it. Text and
    arguments are always masked. `refs` point at records — model and id, or an xml_id —
    never at their contents. A `plan` carries the configuration the agent proposes in
    `arguments`: a summary and its steps, each with where in Odoo, what to set and its risk.
    """

    type:               CaseEventType
    seq:                int
    text:               str = ""
    tool:               str = ""
    arguments:          dict = {}
    refs:               list[dict] = []
    model:              str = ""
    input_tokens:       int = 0
    output_tokens:      int = 0
    cache_read_tokens:  int = 0
    cache_write_tokens: int = 0
    reason:             str = ""


class RevealRequest(msgspec.Struct):
    """Browser to agent: these masked texts, with the real values put back."""

    texts: list[str]


class RevealResponse(msgspec.Struct):
    texts: list[str]
