"""The tools a case is offered, and what each one really calls.

One catalogue, kept here and handed to the runner when its turn starts, so the names the
model sees and the verbs the bridge answers can never drift apart. The runner holds no
copy of this: it is told what it may ask for.

Every tool reads. There is no write here to withhold — the writing half of the functional
mode is a pass, which a person signs, and it does not run inside a conversation.
"""

from __future__ import annotations

import msgspec

MAX_ROWS = 100


class ToolSpec(msgspec.Struct):
    """A tool as a model is offered it, plus the verb the agent turns it into."""

    name: str
    verb: str
    description: str
    schema: dict


def described(name: str, verb: str, description: str, properties: dict, required: list[str]) -> ToolSpec:
    return ToolSpec(
        name=name,
        verb=verb,
        description=description,
        schema={"type": "object", "properties": properties, "required": required},
    )


MODEL_FIELD = {"type": "string", "description": "Technical model name, such as account.tax"}
DOMAIN_FIELD = {
    "type": "array",
    "description": "Odoo domain as a list of conditions, such as [[\"active\", \"=\", true]]. [] for all.",
    "items": {},
}

CATALOG: tuple[ToolSpec, ...] = (
    described(
        "list_models",
        "models",
        "Find models of this Odoo by technical name or label. Use it before reading one you are unsure of.",
        {"query": {"type": "string", "description": "Part of a model name or label, such as invoice or tax"}},
        [],
    ),
    described(
        "describe_model",
        "fields",
        "The fields of one model: name, label, type and what it points at.",
        {"model": MODEL_FIELD},
        ["model"],
    ),
    described(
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
    described(
        "count_grouped",
        "read_group",
        "Count or total records grouped by one or more fields. Cheaper than reading them to count.",
        {
            "model": MODEL_FIELD,
            "domain": DOMAIN_FIELD,
            "group_by": {"type": "array", "items": {"type": "string"}, "description": "Such as [\"state\"]"},
            "measures": {"type": "array", "items": {"type": "string"}, "description": "Such as [\"amount_total:sum\"]"},
        },
        ["model", "group_by"],
    ),
    described(
        "installed_modules",
        "modules",
        "Which modules this database has, and in what state. Ask before assuming a feature exists.",
        {"names": {"type": "array", "items": {"type": "string"}, "description": "Technical names, or [] for all"}},
        [],
    ),
    described(
        "resolve_xmlid",
        "xmlid",
        "The external id of a record, or the record an external id points at.",
        {
            "xml_id": {"type": "string", "description": "Such as base.main_company"},
            "model": {"type": "string", "description": "With record_id, to ask the other way round"},
            "record_id": {"type": "integer"},
        },
        [],
    ),
)


class ToolCatalog:
    """What the runner is allowed to ask for, and how to answer it."""

    def __init__(self, specs: tuple[ToolSpec, ...] = CATALOG) -> None:
        self.specs = specs
        self.by_name = {spec.name: spec for spec in specs}

    def offered(self) -> list[dict]:
        return [
            {"name": spec.name, "description": spec.description, "input_schema": spec.schema}
            for spec in self.specs
        ]

    def knows(self, name: str) -> bool:
        return name in self.by_name

    def verb(self, name: str) -> str:
        return self.by_name[name].verb

    @staticmethod
    def capped(arguments: dict) -> dict:
        asked = dict(arguments)
        if "limit" in asked:
            asked["limit"] = min(int(asked["limit"] or MAX_ROWS), MAX_ROWS)
        return asked
