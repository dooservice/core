"""A model's answer drifts on small things; they are brought to the shape, the rest still fails."""

from __future__ import annotations

import msgspec
import pytest

from dooservice_protocol import ProcessFormData
from dooservice_sdk.business.lenient_shape import LenientShape


class Note(msgspec.Struct):
    title: str
    tags: list[str] = msgspec.field(default_factory=list)
    count: int = 0
    owner: str | None = None


def read(document: dict) -> Note:
    return msgspec.convert(LenientShape.of(document, Note), Note, strict=False)


def test_one_item_where_a_list_was_asked_for_becomes_a_list() -> None:
    assert read({"title": "a", "tags": "journal"}).tags == ["journal"]


def test_a_list_where_one_text_was_asked_for_is_joined() -> None:
    assert read({"title": ["Sales", "Invoicing"]}).title == "Sales, Invoicing"


def test_a_number_where_a_text_was_asked_for_is_text() -> None:
    assert read({"title": 3}).title == "3"


def test_nulls_take_the_default_and_a_missing_required_text_is_empty() -> None:
    note = read({"tags": None, "count": None, "owner": None})
    assert (note.title, note.tags, note.count, note.owner) == ("", [], 0, None)


def test_what_cannot_be_brought_to_the_shape_still_fails() -> None:
    with pytest.raises(msgspec.ValidationError):
        read({"title": "a", "count": {"not": "a number"}})


def test_a_step_using_one_configuration_as_text_reads_as_a_form() -> None:
    document = {
        "identity": {"name": "Sale"},
        "steps": [{"order": 1, "role_ref": "Sales", "action": "Confirms", "uses_config": "Journal Sales"}],
    }
    form = msgspec.convert(LenientShape.of(document, ProcessFormData), ProcessFormData, strict=False)
    assert form.steps[0].uses_config == ["Journal Sales"]
