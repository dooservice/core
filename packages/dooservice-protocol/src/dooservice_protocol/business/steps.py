"""What a case does and what a change does, step by step, in Odoo's terms and without code.

A target is always named, never numbered: the id a rehearsal saw on the test copy is not
the id production has, so every step reaches its record by kind and name.
"""

from __future__ import annotations

import msgspec

Scalar = str | int | float | bool


class SealedAiAccount(msgspec.Struct, frozen=True):
    """The account a model is asked with: its key sealed for the agent that will use it.

    `max_output_tokens` is the most one answer may write, chosen per task by the
    orchestrator so no single call can run up the bill; 0 leaves the agent's own ceiling.
    """

    provider: str
    model: str
    sealed_key: str
    base_url: str = ""
    max_output_tokens: int = 0


class CaseStep(msgspec.Struct):
    """One step of how a case is rehearsed: create a document, call a method on it, set a
    value, or check a field. `document` is a `DocumentKind`; `values` and `expect` name
    fields of its model. A value `{"kind": ..., "name": ...}` is a reference to configuration."""

    kind: str
    document: str
    values: dict[str, Scalar | dict[str, str]] = msgspec.field(default_factory=dict)
    method: str = ""
    expect: dict[str, Scalar] = msgspec.field(default_factory=dict)


class ConfigScope(msgspec.Struct):
    """The set a step applies to when it is not one record: every partner of a category."""

    kind: str
    name: str


class ConfigStep(msgspec.Struct):
    """One step of a change, in a business sentence and in Odoo's terms.

    `matches` is how many records `target_name` found on production when the step was
    planned; anything but one leaves the step with a `blocked_reason` and nothing applies.
    """

    order: int
    action: str
    kind: str
    target_name: str
    values: dict[str, Scalar | dict[str, str]] = msgspec.field(default_factory=dict)
    scope: ConfigScope | None = None
    inverse: ConfigStep | None = None
    label: str = ""
    matches: int = 1
    blocked_reason: str = ""


class ExpectedConfig(msgspec.Struct):
    """What production held when the change was rehearsed: a record of `kind` named
    `name`, with these field values; `exists` False means there was no such record."""

    kind: str
    name: str
    values: dict[str, Scalar] = msgspec.field(default_factory=dict)
    exists: bool = True


class ProcessCase(msgspec.Struct, kw_only=True):
    """A case in business words and, under it, how it is rehearsed: the same steps in
    Odoo's terms. `last_run` is what the platform wrote after the last rehearsal."""

    name: str
    key: str = ""
    given: str = ""
    when: str = ""
    then: str = ""
    interpretation: list[CaseStep] = msgspec.field(default_factory=list)
    last_run: str = ""
