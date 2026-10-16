"""Production is read as a role that can see only the columns the reading asks for.

The queries name their columns; the role makes Postgres refuse every other one, so a
query written wrong one day still cannot read a name, a price or a password.
"""

from __future__ import annotations

from pathlib import Path

from dooservice_sdk.business.constants import READABLE_COLUMNS, READER_ROLE
from dooservice_sdk.business.production import ProductionReading
from dooservice_sdk.business.psql import ReadOnlyPsql
from dooservice_sdk.business.read_role import ReadingRole
from dooservice_sdk.business.refresh import ReadingRefresh

from .business_checkout import PROJECT, Checkout
from .business_production import BusinessProduction
from .business_queries import CONFIGURATION_TABLES, COUNTED_TABLES, SECRET_WORDS


def test_no_column_holding_a_secret_is_granted() -> None:
    granted = [f"{table}.{column}" for table, columns in READABLE_COLUMNS.items() for column in columns]

    assert not [column for column in granted if any(word in column for word in SECRET_WORDS)]


def test_of_a_business_table_only_what_reaches_a_company_country_is_granted() -> None:
    assert READABLE_COLUMNS["res_partner"] == ["id", "country_id"]
    assert READABLE_COLUMNS["res_users"] == ["share", "active"]


def test_only_tables_the_queries_read_are_granted() -> None:
    assert set(READABLE_COLUMNS) <= CONFIGURATION_TABLES | COUNTED_TABLES


def test_the_role_cannot_log_in() -> None:
    assert f"CREATE ROLE {READER_ROLE} NOLOGIN" in ReadingRole.statement()


async def test_every_question_is_asked_as_the_reading_role() -> None:
    docker = BusinessProduction()

    await ProductionReading(ReadOnlyPsql(docker, "acme")).read([])

    for command in docker.commands:
        assert f"SET ROLE {READER_ROLE}" in command


async def test_the_role_is_granted_before_the_first_question(tmp_path: Path) -> None:
    docker = BusinessProduction()

    await ReadingRefresh(docker, tmp_path).run(PROJECT, Checkout.make(tmp_path), "manual")

    assert "GRANT SELECT (%I)" in docker.commands[0][-1]
