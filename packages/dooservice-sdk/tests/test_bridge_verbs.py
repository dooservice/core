"""What a bridge will and will not answer, checked without Odoo in the room.

The verbs are the narrow place everything else passes through, so the fragile parts are
the ones tested here: that a read never returns a credential, that a limit is a limit
whatever was asked for, and that a natural key matching two records stops rather than
picks one.
"""

from __future__ import annotations

from typing import Any

import pytest

from dooservice_sdk.bridge.runtime.verbs import Limits, VerbError, VerbTable


class FakeRecords:
    def __init__(self, model: FakeModel, ids: list[int]) -> None:
        self.model = model
        self.ids = ids

    def __len__(self) -> int:
        return len(self.ids)

    @property
    def id(self) -> int:
        return self.ids[0]

    def exists(self) -> bool:
        return all(record_id in self.model.by_id for record_id in self.ids)

    def get_external_id(self) -> dict:
        return {record_id: self.model.external.get(record_id, "") for record_id in self.ids}

    def fields_get(self) -> dict:
        return self.model.fields

    def read(self, fields: list) -> list:
        return [{name: self.model.by_id[record_id].get(name) for name in fields} for record_id in self.ids]

    def write(self, values: dict) -> bool:
        for record_id in self.ids:
            self.model.by_id[record_id].update(values)
        self.model.written.append(values)
        return True

    def mapped(self, name: str) -> list:
        return [self.model.by_id[record_id].get(name) for record_id in self.ids]

    def __getattr__(self, name: str):
        if name.startswith("_") or name in ("model", "ids"):
            raise AttributeError(name)
        values = [self.model.by_id[record_id].get(name) for record_id in self.ids]
        return values[0] if len(values) == 1 else values


class FakeModel:
    def __init__(self, name: str, fields: dict, rows: list[dict], external: dict | None = None) -> None:
        self.name = name
        self.fields = fields
        self.rows = rows
        self.by_id = {row["id"]: dict(row) for row in rows}
        self.external = external or {}
        self.asked: list[dict] = []
        self.written: list[dict] = []

    def fields_get(self) -> dict:
        return self.fields

    def with_context(self, **context) -> FakeModel:
        return self

    def search_read(self, domain, fields, offset: int = 0, limit: int = 0, order: str = "") -> list:
        self.asked.append({"domain": domain, "fields": list(fields), "limit": limit, "offset": offset, "order": order})
        rows = [{name: row.get(name) for name in fields} for row in self.rows]
        return rows[offset : offset + limit] if limit else rows[offset:]

    def search_count(self, domain) -> int:
        return len(self.rows)

    def search(self, domain, limit: int = 0) -> FakeRecords:
        matching = [row["id"] for row in self.rows if self.matches(row, domain)]
        return FakeRecords(self, matching[:limit] if limit else matching)

    def browse(self, record_id) -> FakeRecords:
        return FakeRecords(self, [record_id])

    def create(self, values: dict) -> FakeRecords:
        new_id = max(self.by_id, default=0) + 1
        self.by_id[new_id] = {"id": new_id, **values}
        self.rows.append(self.by_id[new_id])
        return FakeRecords(self, [new_id])

    @staticmethod
    def matches(row: dict, domain) -> bool:
        return all(row.get(field) == value for field, operator, value in domain if operator == "=")


class FakeEnv:
    def __init__(self, models: dict[str, FakeModel]) -> None:
        self.models = models

    def __contains__(self, name: str) -> bool:
        return name in self.models

    def __getitem__(self, name: str) -> FakeModel:
        return self.models[name]


def taxes() -> FakeModel:
    return FakeModel(
        "account.tax",
        {
            "id": {"type": "integer", "store": True, "string": "ID"},
            "name": {"type": "char", "store": True, "string": "Name"},
            "amount": {"type": "float", "store": True, "string": "Amount"},
            "description": {"type": "html", "store": True, "string": "Description"},
            "logo": {"type": "binary", "store": True, "string": "Logo"},
            "stripe_secret_key": {"type": "char", "store": True, "string": "Stripe key"},
            "computed_total": {"type": "float", "store": False, "string": "Total"},
        },
        [
            {"id": 1, "name": "IGV 18%", "amount": 18.0, "description": "", "logo": b"x", "stripe_secret_key": "sk"},
            {"id": 2, "name": "IGV 10%", "amount": 10.0, "description": "", "logo": b"x", "stripe_secret_key": "sk"},
            {"id": 3, "name": "IGV 18%", "amount": 18.0, "description": "", "logo": b"x", "stripe_secret_key": "sk"},
        ],
        external={1: "l10n_generic.tax_igv"},
    )


def bridge(mode: str, models: dict[str, FakeModel], **limits) -> tuple[Any, dict]:
    """The verbs of the mode asked for, which is why they are not typed as the read ones."""
    settings = Limits(
        max_rows=limits.get("max_rows", 200),
        max_groups=limits.get("max_groups", 100),
        secret_hints=limits.get("secret_hints", ("password", "secret", "token")),
        withheld_models=limits.get("withheld_models", ("ir.logging",)),
        withheld_fields=limits.get("withheld_fields", {"res.users": ("password",)}),
        callable_methods=limits.get("callable_methods", ("action_confirm",)),
    )
    verbs, table = VerbTable.build(mode, settings)
    verbs.bind(FakeEnv(models))
    return verbs, table


def test_a_read_bridge_has_no_verb_that_writes() -> None:
    """The refusal is the missing entry, not a check inside `create`: a bridge opened to
    read cannot be talked into writing, because nothing in it writes."""
    _, table = bridge("read", {"account.tax": taxes()})

    assert "create" not in table
    assert "write" not in table
    assert "install_modules" not in table
    assert "search_read" in table


def test_reading_a_model_asks_only_for_fields_worth_returning() -> None:
    """No field list means the stored ones — minus the binary, which nobody is reading
    through a bridge, and minus anything that looks like a credential."""
    model = taxes()
    verbs, _ = bridge("read", {"account.tax": model})

    verbs.search_read("account.tax")

    asked = model.asked[0]["fields"]
    assert "name" in asked
    assert "amount" in asked
    assert "logo" not in asked
    assert "stripe_secret_key" not in asked
    assert "computed_total" not in asked


def test_a_field_named_like_a_secret_is_withheld_even_when_asked_for() -> None:
    """The hint catches what no list could: a key of a module nobody here has heard of."""
    model = taxes()
    verbs, _ = bridge("read", {"account.tax": model})

    verbs.search_read("account.tax", fields=["name", "stripe_secret_key"])

    assert model.asked[0]["fields"] == ["name"]


def test_the_limit_is_the_bridge_s_and_not_the_caller_s() -> None:
    model = taxes()
    verbs, _ = bridge("read", {"account.tax": model}, max_rows=2)

    answer = verbs.search_read("account.tax", limit=500)

    assert model.asked[0]["limit"] == 2
    assert len(answer["rows"]) == 2
    assert answer["total"] == 3
    assert answer["truncated"] is True


def test_a_withheld_model_is_refused_by_name() -> None:
    verbs, _ = bridge("read", {"ir.logging": FakeModel("ir.logging", {}, [])})

    with pytest.raises(VerbError) as raised:
        verbs.search_read("ir.logging")

    assert raised.value.kind == "withheld_model"


def test_a_model_that_is_not_installed_says_so() -> None:
    verbs, _ = bridge("read", {"account.tax": taxes()})

    with pytest.raises(VerbError) as raised:
        verbs.search_read("sale.order")

    assert raised.value.kind == "unknown_model"


def test_an_external_id_resolves_both_ways() -> None:
    data = FakeModel(
        "ir.model.data",
        {},
        [{"id": 9, "module": "l10n_generic", "name": "tax_igv", "model": "account.tax", "res_id": 1}],
    )
    verbs, _ = bridge("read", {"account.tax": taxes(), "ir.model.data": data})

    assert verbs.xmlid(xml_id="l10n_generic.tax_igv") == {
        "xml_id": "l10n_generic.tax_igv",
        "model": "account.tax",
        "id": 1,
    }
    assert verbs.xmlid(model="account.tax", record_id=1)["xml_id"] == "l10n_generic.tax_igv"


def test_a_natural_key_that_matches_two_records_stops() -> None:
    """The whole point of a natural key is that it names one record. Two is not a tie to
    break, it is a plan that cannot be repeated on another database."""
    verbs, _ = bridge("apply", {"account.tax": taxes()})

    with pytest.raises(VerbError) as raised:
        verbs.resolve_key("account.tax", {"name": "IGV 18%"})

    assert raised.value.kind == "ambiguous"


def test_a_natural_key_that_matches_nothing_stops_too() -> None:
    verbs, _ = bridge("apply", {"account.tax": taxes()})

    with pytest.raises(VerbError) as raised:
        verbs.resolve_key("account.tax", {"name": "IGV 5%"})

    assert raised.value.kind == "not_found"


def test_writing_reports_what_the_field_held_before_and_after() -> None:
    """A pass is reviewed as a diff, so the verb that writes is also the one that says
    what it changed, read from the database on both sides of the write."""
    model = taxes()
    verbs, _ = bridge("apply", {"account.tax": model})

    answer = verbs.write("account.tax", key={"name": "IGV 10%"}, values={"amount": 12.0})

    assert answer["before"] == {"amount": 10.0}
    assert answer["after"] == {"amount": 12.0}


def test_archiving_a_model_without_an_active_field_is_refused() -> None:
    verbs, _ = bridge("apply", {"account.tax": taxes()})

    with pytest.raises(VerbError) as raised:
        verbs.archive("account.tax", key={"name": "IGV 10%"})

    assert raised.value.kind == "not_archivable"


def journals() -> FakeModel:
    return FakeModel(
        "account.journal",
        {
            "id": {"type": "integer", "store": True, "string": "ID"},
            "code": {"type": "char", "store": True, "string": "Code"},
            "name": {"type": "char", "store": True, "string": "Name"},
            "active": {"type": "boolean", "store": True, "string": "Active"},
        },
        [{"id": 1, "code": "PTTY", "name": "Petty cash", "active": True}],
    )


def test_a_peek_says_what_a_record_holds_without_changing_it() -> None:
    """What production is asked before it is written to, and the whole of the drift check."""
    model = journals()
    verbs, _ = bridge("apply", {"account.journal": model})

    answer = verbs.peek("account.journal", key={"code": "PTTY"}, fields=["name"])

    assert answer == {"found": True, "id": 1, "values": {"name": "Petty cash", "active": True}}
    assert model.written == []


def test_a_peek_at_a_record_that_is_not_there_is_an_answer_rather_than_an_error() -> None:
    verbs, _ = bridge("apply", {"account.journal": journals()})

    answer = verbs.peek("account.journal", key={"code": "BANK"}, fields=["name"])

    assert answer == {"found": False, "reason": "not_found", "values": {}}


def test_an_archive_is_undone_by_a_restore() -> None:
    """A rollback has to reach a record that archiving made invisible to an ordinary search."""
    model = journals()
    verbs, _ = bridge("apply", {"account.journal": model})

    verbs.archive("account.journal", key={"code": "PTTY"})
    answer = verbs.restore("account.journal", key={"code": "PTTY"})

    assert answer == {"id": 1, "restored": True}
    assert model.by_id[1]["active"] is True


def test_a_read_bridge_can_neither_peek_nor_restore() -> None:
    _, table = bridge("read", {"account.journal": journals()})

    assert "peek" not in table
    assert "restore" not in table


def test_an_expectation_compares_with_the_tolerance_it_was_given() -> None:
    verbs, _ = bridge("test", {"account.tax": taxes()})

    close = verbs.expect("account.tax", field="amount", key={"name": "IGV 10%"}, equals=10.004, tolerance=0.01)
    far = verbs.expect("account.tax", field="amount", key={"name": "IGV 10%"}, equals=11.0, tolerance=0.01)

    assert close["ok"] is True
    assert far["ok"] is False
    assert far["actual"] == 10.0


def test_an_expectation_that_asks_nothing_is_an_error_rather_than_a_pass() -> None:
    """A test that checks nothing and reports green is worse than no test at all."""
    verbs, _ = bridge("test", {"account.tax": taxes()})

    with pytest.raises(VerbError) as raised:
        verbs.expect("account.tax", field="amount", key={"name": "IGV 10%"})

    assert raised.value.kind == "empty_expectation"


def test_only_the_methods_the_agent_allowed_can_be_called() -> None:
    verbs, _ = bridge("test", {"account.tax": taxes()}, callable_methods=("action_confirm",))

    with pytest.raises(VerbError) as raised:
        verbs.call("account.tax", method="unlink", key={"name": "IGV 10%"})

    assert raised.value.kind == "method_not_allowed"
