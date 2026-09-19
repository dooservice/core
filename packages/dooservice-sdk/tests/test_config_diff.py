"""Turning two photographs into operations, which is where a pass comes from.

Every test here is a thing that happens in a real session — something configured, changed,
archived, deleted — and what matters is not only which operation comes out, but which ones
refuse to come out. A diff that quietly repeats a deletion, or that matches two records
because they happen to share a name, is worse than one that says it cannot.
"""

from __future__ import annotations

from datetime import UTC, datetime

from dooservice_sdk.configuration import ConfigCatalog, ConfigSnapshot, DiffBuilder, ModelRows

COMPANY = {"id": 1, "name": "Acme", "vat": "20613252844", "xml_id": "base.main_company", "active": True}


def snapshot(models: dict, modules: tuple[str, ...] = ("base",)) -> ConfigSnapshot:
    held = {}
    for model, (rows, relations) in models.items():
        held[model] = ModelRows(model=model, rows=rows, relations=relations, captured=sorted(rows[0]) if rows else [])
    return ConfigSnapshot(
        database="acme",
        odoo_version="19.0",
        taken_at=datetime.now(UTC),
        modules=list(modules),
        models=held,
    )


def companies(rows: list[dict] | None = None) -> dict:
    return {"res.company": (rows if rows is not None else [dict(COMPANY)], {})}


def builder() -> DiffBuilder:
    return DiffBuilder(ConfigCatalog.for_version("19.0"))


def journals(rows: list[dict]) -> dict:
    return {"account.journal": (rows, {"company_id": "res.company"})}


def journal(code: str, name: str, **extra) -> dict:
    return {"id": extra.pop("id", 10), "code": code, "name": name, "type": "bank", "company_id": [1, "Acme"],
            "active": extra.pop("active", True), "xml_id": "", **extra}


def test_nothing_changed_is_no_operations() -> None:
    before = snapshot(companies() | journals([journal("BNK1", "Bank")]))
    after = snapshot(companies() | journals([journal("BNK1", "Bank")]))

    diff = builder().between(before, after)

    assert diff.empty


def test_a_new_record_travels_named_by_its_code_and_its_company() -> None:
    """The key is what makes this repeatable: the journal arrives pointing at the company
    with the same tax number, not at whatever holds id 1 over there."""
    before = snapshot(companies() | journals([]))
    after = snapshot(companies() | journals([journal("BNK1", "Bank")]))

    diff = builder().between(before, after)

    created = diff.operations[0]
    assert created.operation == "create"
    assert created.model == "account.journal"
    assert created.key["code"] == "BNK1"
    assert created.key["company_id"] == {"lookup": {"model": "res.company", "key": {"xml_id": "base.main_company"}}}
    assert created.values["name"] == "Bank"


def test_only_the_fields_that_changed_travel_and_the_old_value_comes_along() -> None:
    before = snapshot(companies() | journals([journal("BNK1", "Bank")]))
    after = snapshot(companies() | journals([journal("BNK1", "Main bank")]))

    diff = builder().between(before, after)

    changed = diff.operations[0]
    assert changed.operation == "update"
    assert changed.values == {"name": "Main bank"}
    assert changed.previous == {"name": "Bank"}


def test_archiving_something_the_catalogue_allows_becomes_an_archive() -> None:
    before = snapshot(companies() | journals([journal("BNK1", "Bank")]))
    after = snapshot(companies() | journals([journal("BNK1", "Bank", active=False)]))

    diff = builder().between(before, after)

    assert diff.operations[0].operation == "archive"
    assert diff.operations[0].risk == "high"


def test_archiving_a_company_is_a_decision_for_a_person() -> None:
    before = snapshot(companies())
    after = snapshot(companies([dict(COMPANY, active=False)]))

    diff = builder().between(before, after)

    assert not diff.operations
    assert "decision for a person" in diff.manual[0].reason


def test_a_record_that_is_gone_is_never_deleted_in_production() -> None:
    before = snapshot(companies() | journals([journal("BNK1", "Bank")]))
    after = snapshot(companies() | journals([]))

    diff = builder().between(before, after)

    assert not diff.operations
    assert diff.manual[0].key["code"] == "BNK1"
    assert "never repeated automatically" in diff.manual[0].reason


def test_modules_are_installed_before_anything_else_in_the_plan() -> None:
    """A journal of a type that module brings cannot be created before the module is."""
    before = snapshot(companies() | journals([]), modules=("base",))
    after = snapshot(companies() | journals([journal("BNK1", "Bank")]), modules=("base", "account"))

    diff = builder().between(before, after)

    assert diff.operations[0].operation == "install_modules"
    assert diff.operations[0].values["names"] == ["account"]
    assert diff.operations[0].order < diff.operations[1].order
    assert diff.modules == ["account"]


def test_uninstalling_is_reported_and_not_repeated() -> None:
    before = snapshot(companies(), modules=("base", "account"))
    after = snapshot(companies(), modules=("base",))

    diff = builder().between(before, after)

    assert not diff.operations
    assert "uninstalling" in diff.manual[0].reason


def test_records_that_share_a_name_are_reported_rather_than_guessed() -> None:
    """Two journals with the same code and no external id name nothing. When one of them
    changes, the diff says so instead of matching one at random."""
    before = snapshot(companies() | journals([journal("SAME", "First", id=10), journal("SAME", "Second", id=11)]))
    after = snapshot(companies() | journals([journal("SAME", "First", id=10), journal("SAME", "Renamed", id=11)]))

    diff = builder().between(before, after)

    assert not diff.operations
    assert "no name that tells them apart" in diff.manual[0].reason


def test_records_nobody_can_name_are_not_mentioned_while_they_sit_still() -> None:
    """A note on every diff of an environment nobody touched is noise, and noise is how a
    reviewer learns to skip the notes that matter."""
    twins = [journal("SAME", "First", id=10), journal("SAME", "Second", id=11)]
    before = snapshot(companies() | journals(twins))
    after = snapshot(companies() | journals(twins))

    diff = builder().between(before, after)

    assert diff.empty


def test_a_value_pointing_at_something_not_captured_leaves_as_a_manual_step() -> None:
    """A currency the snapshot never read cannot be described without an id, so the
    journal that points at it is handed over rather than half repeated."""
    before = snapshot(companies() | journals([]))
    relations = {"company_id": "res.company", "currency_id": "res.currency"}
    rows = [journal("BNK1", "Bank", currency_id=[3, "PEN"])]
    after = snapshot(companies() | {"account.journal": (rows, relations)})

    diff = builder().between(before, after)

    assert not diff.operations
    assert "not captured" in diff.manual[0].reason


def test_the_risk_of_a_diff_is_the_riskiest_thing_in_it() -> None:
    before = snapshot(companies() | journals([]))
    after = snapshot(companies() | journals([journal("BNK1", "Bank")]))

    diff = builder().between(before, after)

    assert diff.risk == "high"
