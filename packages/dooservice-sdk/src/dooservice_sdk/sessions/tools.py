"""What a session may ask of an Odoo, and what each request really calls.

Six ways of looking and none of writing. The names are the model's side of it; the verb is
the bridge's, and the mapping lives here so a change in one never silently becomes a change
in the other.

Two more tools close a turn instead of looking: one to hand over a proposal, one to refuse.
A model that has nothing left to look at has to say which of the two it means, and that is
what keeps a turn from ending in a paragraph nobody can act on.
"""

from __future__ import annotations

import msgspec

MAX_ROWS = 200

MODEL_FIELD = {"type": "string", "description": "Technical model name, such as account.tax"}
DOMAIN_FIELD = {
    "type": "array",
    "description": 'Odoo domain as a list of conditions, such as [["active", "=", true]]. [] for all.',
    "items": {},
}


class Tool(msgspec.Struct):
    """A tool as the model is offered it, plus the bridge verb it becomes."""

    name:        str
    verb:        str
    description: str
    properties:  dict
    required:    list[str] = msgspec.field(default_factory=list)

    def offered(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": {"type": "object", "properties": self.properties, "required": self.required},
        }


LOOKING: tuple[Tool, ...] = (
    Tool(
        "list_models",
        "models",
        "Find models of this Odoo by technical name or label. Use it before reading one you are unsure of.",
        {"query": {"type": "string", "description": "Part of a model name or label, such as invoice or tax"}},
    ),
    Tool(
        "describe_model",
        "fields",
        "The fields of one model: name, label, type and what it points at.",
        {"model": MODEL_FIELD},
        ["model"],
    ),
    Tool(
        "read_records",
        "search_read",
        "Read records of one model. Ask for the fields you need; personal data comes back masked.",
        {
            "model": MODEL_FIELD,
            "domain": DOMAIN_FIELD,
            "fields": {"type": "array", "items": {"type": "string"}, "description": "Field names"},
            "limit": {"type": "integer", "description": f"1 to {MAX_ROWS}"},
        },
        ["model"],
    ),
    Tool(
        "count_grouped",
        "read_group",
        "Count or total records grouped by one or more fields. Cheaper than reading them to count.",
        {
            "model": MODEL_FIELD,
            "domain": DOMAIN_FIELD,
            "group_by": {"type": "array", "items": {"type": "string"}, "description": 'Such as ["state"]'},
            "measures": {"type": "array", "items": {"type": "string"}, "description": 'Such as ["amount_total:sum"]'},
        },
        ["model", "group_by"],
    ),
    Tool(
        "installed_modules",
        "modules",
        "Which modules this database has, and in what state. Ask before assuming a feature exists.",
        {"names": {"type": "array", "items": {"type": "string"}, "description": "Technical names, or [] for all"}},
    ),
    Tool(
        "resolve_xmlid",
        "xmlid",
        "The external id of a record, or the record an external id points at.",
        {
            "xml_id": {"type": "string", "description": "Such as base.main_company"},
            "model": {"type": "string", "description": "With record_id, to ask the other way round"},
            "record_id": {"type": "integer"},
        },
    ),
)

ACTION_SCHEMA = {
    "type": "array",
    "description": "The actions to run, in order. Each one is a verb, a model and how many records.",
    "items": {
        "type": "object",
        "properties": {
            "verb": {"type": "string", "enum": ["create", "write", "install", "call"]},
            "model": {"type": "string", "description": "Model or, for install, the module names joined by commas"},
            "says": {"type": "string", "description": "What the person reads: plain words, no ORM jargon"},
            "count": {"type": "integer", "description": "How many records this action touches"},
            "data": {"type": "array", "items": {"type": "object"}, "description": "The values to write"},
        },
        "required": ["verb", "model", "says", "count"],
    },
}

MISSING_SCHEMA = {
    "type": "array",
    "description": "Values this task needs that nobody has said yet. Empty when nothing is missing.",
    "items": {
        "type": "object",
        "properties": {
            "field": {"type": "string", "description": "Technical field, such as vat"},
            "label": {"type": "string", "description": "What the person calls it in their country, such as RUC"},
            "why": {"type": "string", "description": "What it is needed for, in one line"},
        },
        "required": ["field", "label", "why"],
    },
}

#: How a turn ends. Proposing and refusing are the only two ways out that mean anything to
#: the person waiting; a turn that just stops talking is a turn that failed.
PROPOSING: tuple[Tool, ...] = (
    Tool(
        "propose",
        "",
        "Hand over the actions to run. Nothing is written until a person approves them.",
        {
            "understood": {"type": "string", "description": "What was asked, in one sentence, as you read it"},
            "actions": ACTION_SCHEMA,
            "missing": MISSING_SCHEMA,
        },
        ["understood", "actions"],
    ),
    Tool(
        "refuse",
        "",
        "Say this cannot be done here, and why. Use it for anything outside what the session may do.",
        {"reason": {"type": "string", "description": "What cannot be done and what it would take"}},
        ["reason"],
    ),
)

PLANNING: tuple[Tool, ...] = (
    Tool(
        "plan",
        "",
        "Hand over the tasks that usually make sense on this environment, in the order they are done.",
        {
            "tasks": {
                "type": "array",
                "description": "One line each, phrased as something a person would ask for.",
                "items": {"type": "string"},
            }
        },
        ["tasks"],
    ),
)


def offered(closing: tuple[Tool, ...]) -> list[dict]:
    return [tool.offered() for tool in (*LOOKING, *closing)]


def verb_of(name: str) -> str:
    """The bridge verb behind a tool, or empty for the ones that close a turn."""
    for tool in LOOKING:
        if tool.name == name:
            return tool.verb
    return ""


def capped(arguments: dict) -> dict:
    """A limit the model cannot talk its way past: rows come back capped, always."""
    if "limit" in arguments:
        arguments["limit"] = max(1, min(int(arguments["limit"] or MAX_ROWS), MAX_ROWS))
    return arguments
