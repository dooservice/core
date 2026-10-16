"""Of a business table the reading takes only counts, grouped by a state, a type or configuration.

A count is how many there are of each kind: it says how the company works without saying
anything of one sale, one invoice or one person. The only value that leaves a business
table is the grouped column itself, a state or a type, or the name of the configuration
it points at; never an amount, a date, a partner or a user.
"""

from __future__ import annotations

from dooservice_sdk.business.constants import READABLE_COLUMNS, USAGE_DIMENSIONS
from dooservice_sdk.business.usage_queries import UsageQueries

from .business_queries import CONFIGURATION_TABLES, COUNTED_TABLES, QueryText

PERSONAL_OR_AMOUNTS = ("partner", "user", "amount", "price", "date", "name", "email", "phone", "street", "vat")


def test_a_business_table_is_only_ever_counted() -> None:
    grouped = {column for _, _, column, _, _ in USAGE_DIMENSIONS}
    for sql in QueryText.all():
        if not QueryText.tables(sql) & COUNTED_TABLES:
            continue
        selected = sql.split(" FROM ")[0]
        value = selected.split(" AS dimension, ")[1].split(" AS value")[0]
        assert selected.startswith("SELECT '"), sql
        assert selected.endswith(" AS value, count(*) AS rows"), sql
        assert value == "to_jsonb(j.name)" or value.removeprefix("to_jsonb(t.").removesuffix(")") in grouped, sql
        assert sql.endswith(" GROUP BY 3"), sql


def test_no_count_is_grouped_by_a_person_an_amount_or_a_date() -> None:
    """A reference to configuration, a pricelist, is grouped by the configuration's name; a plain
    column must not be a person, an amount or a date."""
    for _, _, column, joined, _ in USAGE_DIMENSIONS:
        if not joined:
            assert not [word for word in PERSONAL_OR_AMOUNTS if word in column], column


def test_of_a_counted_table_only_its_grouping_columns_are_granted() -> None:
    grouped = {(table, column) for _, table, column, _, _ in USAGE_DIMENSIONS}
    conditions = {"is_subscription", "move_type", "state"}
    for table in COUNTED_TABLES:
        for column in READABLE_COLUMNS[table]:
            assert (table, column) in grouped or column in conditions, f"{table}.{column}"


def test_a_reference_shows_the_configurations_name() -> None:
    sql = dict(UsageQueries.dimensions())["usage:account.move:journal_id"][0]

    assert "to_jsonb(j.name) AS value" in sql
    assert "LEFT JOIN account_journal j ON j.id = t.journal_id" in sql
    assert "account_journal" in CONFIGURATION_TABLES
