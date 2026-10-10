"""The agent's schema goes through migrations, and a database from before them catches up once."""

from __future__ import annotations

from pathlib import Path
import sqlite3

from tortoise import Tortoise

from dooservice_db_agent import close_db, init_db
from dooservice_models import MODELS_MODULE

APPLIED = [("0001_initial",), ("0002_backups_keep_their_checksum",)]


async def made_before_migrations(path: Path) -> None:
    """A database as `generate_schemas` left it, from a release before the backups table."""
    await Tortoise.init(db_url=f"sqlite://{path}", modules={"models": [MODELS_MODULE]})
    await Tortoise.generate_schemas(safe=True)
    await Tortoise.close_connections()
    connection = sqlite3.connect(path)
    connection.execute('DROP TABLE "backups"')
    connection.commit()
    connection.close()


def rows(path: Path, query: str) -> list[tuple]:
    connection = sqlite3.connect(path)
    found = list(connection.execute(query))
    connection.close()
    return found


async def test_a_new_server_gets_its_schema_from_the_migrations(tmp_path: Path) -> None:
    database = tmp_path / "agent.db"
    await init_db(f"sqlite://{database}")
    await close_db()
    assert rows(database, "SELECT name FROM tortoise_migrations") == APPLIED
    assert rows(database, "SELECT name FROM sqlite_master WHERE name = 'environments'")


async def test_a_database_from_before_migrations_gets_its_tables_and_is_stamped(tmp_path: Path) -> None:
    database = tmp_path / "agent.db"
    await made_before_migrations(database)

    await init_db(f"sqlite://{database}")
    await close_db()

    assert rows(database, "SELECT name FROM sqlite_master WHERE name = 'backups'")
    assert rows(database, "SELECT name FROM tortoise_migrations") == APPLIED


async def test_a_server_from_before_the_checksum_gets_the_column(tmp_path: Path) -> None:
    database = tmp_path / "agent.db"
    await init_db(f"sqlite://{database}")
    await close_db()
    connection = sqlite3.connect(database)
    connection.execute('ALTER TABLE "backups" DROP COLUMN "sha256"')
    connection.execute("DELETE FROM tortoise_migrations WHERE name = '0002_backups_keep_their_checksum'")
    connection.commit()
    connection.close()

    await init_db(f"sqlite://{database}")
    await close_db()

    assert ("sha256",) in rows(database, "SELECT name FROM pragma_table_info('backups')")
