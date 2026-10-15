"""Production is read as a role that can see only the columns the brain asks for.

The queries name their columns; the role makes Postgres refuse every other one, so a
query written wrong one day still cannot read a name, a price or a password.
"""

from __future__ import annotations

from pathlib import Path

from dooservice_sdk.brain.constants import BRAIN_READER_ROLE, READABLE_COLUMNS
from dooservice_sdk.brain.production import ProductionReading
from dooservice_sdk.brain.psql import ReadOnlyPsql
from dooservice_sdk.brain.read_role import BrainReadRole
from dooservice_sdk.brain.refresh import BrainRefresh

from .brain_checkout import PROJECT, Checkout
from .brain_production import BrainProduction
from .brain_queries import CONFIGURATION_TABLES, COUNTED_TABLES, SECRET_WORDS


def test_no_column_holding_a_secret_is_granted() -> None:
    granted = [f"{table}.{column}" for table, columns in READABLE_COLUMNS.items() for column in columns]

    assert not [column for column in granted if any(word in column for word in SECRET_WORDS)]


def test_of_a_business_table_only_what_reaches_a_company_country_is_granted() -> None:
    assert READABLE_COLUMNS["res_partner"] == ["id", "country_id"]
    assert READABLE_COLUMNS["res_users"] == ["share", "active"]


def test_only_tables_the_queries_read_are_granted() -> None:
    assert set(READABLE_COLUMNS) <= CONFIGURATION_TABLES | COUNTED_TABLES


def test_the_role_cannot_log_in() -> None:
    assert f"CREATE ROLE {BRAIN_READER_ROLE} NOLOGIN" in BrainReadRole.statement()


async def test_every_question_is_asked_as_the_reading_role() -> None:
    docker = BrainProduction()

    await ProductionReading(ReadOnlyPsql(docker, "acme")).read([])

    for command in docker.commands:
        assert f"SET ROLE {BRAIN_READER_ROLE}" in command


async def test_the_role_is_granted_before_the_first_question(tmp_path: Path) -> None:
    docker = BrainProduction()

    await BrainRefresh(docker, tmp_path).run(PROJECT, Checkout.make(tmp_path), "manual")

    assert "GRANT SELECT (%I)" in docker.commands[0][-1]
