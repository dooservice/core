"""What a ticket carries to the agents, and what the Odoo side gets back about one."""

from __future__ import annotations

import msgspec

from .form import ProcessFormData


class TicketTurn(msgspec.Struct):
    author: str
    text: str


class TicketContext(msgspec.Struct):
    """A ticket as the agents see it: the texts people wrote, the screen it came from and
    the shape of its record — states, links and flags — never a value of the record."""

    number: int
    kind: str
    title: str
    text: str
    screen_model: str = ""
    record_shape: dict[str, str | bool | None] = msgspec.field(default_factory=dict)
    language: str = ""
    history: list[TicketTurn] = msgspec.field(default_factory=list)
    process_form: ProcessFormData | None = None
    user_can_request: bool = False


class FormSummary(msgspec.Struct):
    """One reviewed process as Reception sees it when it classifies a ticket."""

    code: str
    name: str
    area: str
    steps: list[str] = msgspec.field(default_factory=list)


class TicketMessage(msgspec.Struct):
    author: str
    text: str
    author_name: str = ""
    cards: list[dict] = msgspec.field(default_factory=list)
    created_at: str = ""


class TicketOutcome(msgspec.Struct):
    """A ticket as the customer's Odoo shows it after the orchestrator acted on it."""

    id: str
    number: int
    state: str
    change_stage: str = ""
    deadline: str = ""
    messages: list[TicketMessage] = msgspec.field(default_factory=list)
