"""Every migration of the agent's database runs on a server that already has rows.

A server is never empty: it has its environments, its backups, its jobs. SQLite adds a
NOT NULL column to a table with rows only when the database itself has the default, so a
column added without one stops the agent from starting on every real server while every
test on an empty database passes. That is how 1.102.0 was rolled back everywhere.
"""

from __future__ import annotations

import importlib
import pkgutil

from tortoise.fields import Field
from tortoise.migrations import operations as ops

from dooservice_db_agent import migrations


def added_fields() -> list[tuple[str, ops.AddField]]:
    found = []
    for module in pkgutil.iter_modules(migrations.__path__):
        migration = importlib.import_module(f"{migrations.__name__}.{module.name}").Migration
        found += [(module.name, op) for op in migration.operations if isinstance(op, ops.AddField)]
    return found


def needs_a_default(op: ops.AddField) -> bool:
    field = op.field
    return isinstance(field, Field) and not field.null and not field.has_db_default()


def test_a_column_added_to_a_table_brings_the_default_the_database_needs() -> None:
    missing = [f"{name}: {op.model_name}.{op.name}" for name, op in added_fields() if needs_a_default(op)]

    assert missing == [], "a NOT NULL column needs db_default, or servers with rows cannot migrate"


def test_the_guard_sees_the_columns_added_so_far() -> None:
    assert ("0002_backups_keep_their_checksum", "sha256") in [(name, op.name) for name, op in added_fields()]
