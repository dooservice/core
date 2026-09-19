"""Keeping photographs on the server they were taken on.

Two of them are needed at once and the old ones are worth a while, so what is tested here
is that one comes back exactly as it went in, that they do not pile up forever, and that
asking for one that is not there says so instead of returning something empty.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from dooservice_sdk.configuration import ConfigSnapshot, ModelRows, SnapshotStore
from dooservice_sdk.errors import SnapshotNotFoundError

ENVIRONMENT = "3f2b1a90-0000-0000-0000-000000000001"


def snapshot(name: str = "Acme") -> ConfigSnapshot:
    rows = [{"id": 1, "name": name, "vat": "20613252844", "active": True, "xml_id": "base.main_company"}]
    return ConfigSnapshot(
        database="acme",
        odoo_version="19.0",
        taken_at=datetime.now(UTC),
        modules=["base", "account"],
        models={"res.company": ModelRows(model="res.company", rows=rows, relations={}, captured=["name", "vat"])},
        digest="abc123",
    )


def test_a_photograph_comes_back_as_it_went_in(tmp_path) -> None:
    store = SnapshotStore(tmp_path)

    record = store.keep(ENVIRONMENT, snapshot(), purpose="session opened")
    restored = store.load(ENVIRONMENT, record.id)

    assert record.digest == "abc123"
    assert record.record_count == 1
    assert record.purpose == "session opened"
    assert restored.models["res.company"].rows[0]["name"] == "Acme"
    assert restored.modules == ["base", "account"]


def test_what_the_orchestrator_is_told_does_not_include_the_rows(tmp_path) -> None:
    """The record is what leaves the customer's server. The configuration stays."""
    record = SnapshotStore(tmp_path).keep(ENVIRONMENT, snapshot())

    assert not hasattr(record, "rows")
    assert record.record_count == 1
    assert record.model_count == 1
    assert record.environment_id == ENVIRONMENT
    assert record.odoo_version == "19.0"


def test_old_photographs_are_forgotten_and_the_recent_ones_are_not(tmp_path) -> None:
    store = SnapshotStore(tmp_path, kept=3)

    kept = [store.keep(ENVIRONMENT, snapshot(name=f"Acme {number}")) for number in range(5)]

    assert len(store.stored(ENVIRONMENT)) == 3
    assert store.load(ENVIRONMENT, kept[-1].id).models["res.company"].rows[0]["name"] == "Acme 4"
    with pytest.raises(SnapshotNotFoundError):
        store.load(ENVIRONMENT, kept[0].id)


def test_asking_for_one_that_is_not_there_says_which(tmp_path) -> None:
    with pytest.raises(SnapshotNotFoundError) as raised:
        SnapshotStore(tmp_path).load(ENVIRONMENT, "20260101000000-deadbeef")

    assert "20260101000000-deadbeef" in str(raised.value)


def test_an_environment_that_is_deleted_takes_its_photographs_with_it(tmp_path) -> None:
    store = SnapshotStore(tmp_path)
    store.keep(ENVIRONMENT, snapshot())

    store.forget_environment(ENVIRONMENT)

    assert store.stored(ENVIRONMENT) == []
    assert not (tmp_path / ENVIRONMENT).exists()
