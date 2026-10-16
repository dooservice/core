"""The reading takes how production is set up and never what is in it.

Every query names its tables and columns; this reads them as text and checks that no
query looks at a business table, and that no column holding a secret or a domain of
records is asked for. A column a query did return by accident still does not reach the
facts: the builder picks every value by name.
"""

from __future__ import annotations

from dooservice_sdk.business import queries
from dooservice_sdk.business.facts import FactsBuilder
from dooservice_sdk.business.production import ProductionReading
from dooservice_sdk.business.psql import ReadOnlyPsql

from .business_production import BusinessProduction
from .business_queries import CONFIGURATION_TABLES, COUNTED_TABLES, SECRET_WORDS, QueryText


def test_every_query_reads_only_configuration_tables_or_counts() -> None:
    read = set().union(*(QueryText.tables(sql) for sql in QueryText.all()))

    allowed = CONFIGURATION_TABLES | COUNTED_TABLES
    assert read <= allowed, f"tables that are neither configuration nor counted: {read - allowed}"


def test_the_one_business_table_is_joined_for_the_company_country_only() -> None:
    """`res_partner` is how a company's country is reached; nothing of it is selected."""
    joined = [sql for sql in QueryText.all() if "res_partner" in QueryText.tables(sql)]

    assert joined == list(queries.COMPANIES)
    assert "p." not in joined[0].split(" FROM ")[0]


def test_no_query_asks_for_a_secret_or_a_record_domain() -> None:
    for sql in QueryText.all():
        assert not [word for word in SECRET_WORDS if word in sql.lower()], sql


def test_no_query_takes_a_whole_row() -> None:
    for sql in QueryText.all():
        assert "*" not in sql.split(" FROM ")[0].replace("count(*)", ""), sql


async def test_a_column_nobody_named_does_not_reach_the_facts() -> None:
    reading = await ProductionReading(ReadOnlyPsql(BusinessProduction(), "acme")).read(["acme_sales"])

    facts = FactsBuilder(reading, {}, {}).build()

    assert "somebody@customer.example" not in str(facts)
    assert facts["field:sale.order.x_channel"]["manual"] is True


async def test_every_question_runs_in_a_read_only_session() -> None:
    docker = BusinessProduction()

    await ProductionReading(ReadOnlyPsql(docker, "acme")).read([])

    assert docker.commands
    for command in docker.commands:
        assert command[command.index("-c") + 1] == "SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY"
