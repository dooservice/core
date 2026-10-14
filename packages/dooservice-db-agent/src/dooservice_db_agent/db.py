"""Database lifecycle: the agent's schema goes through migrations, as the orchestrator's does.

A server whose database was made before migrations — by `generate_schemas`, release after
release — gets the tables it lacks and the initial migration stamped as applied without
running it. That is enough because, until migrations, no release ever added a column, only
tables. From then on every change to the models is a migration in `migrations/`, applied
at start.
"""

from __future__ import annotations

from tortoise import Tortoise, connections
from tortoise.migrations.api.migrate import migrate

from dooservice_models import MODELS_MODULE

APP_LABEL = "models"
MIGRATIONS_MODULE = "dooservice_db_agent.migrations"
MIGRATIONS_TABLE = "tortoise_migrations"
BASELINE_MIGRATION = "0001_initial"
SENTINEL_TABLE = "environments"


class AgentSchema:
    @staticmethod
    def config(db_url: str) -> dict:
        return {
            "connections": {"default": db_url},
            "apps": {
                APP_LABEL: {
                    "models": [MODELS_MODULE],
                    "default_connection": "default",
                    "migrations": MIGRATIONS_MODULE,
                },
            },
        }

    @staticmethod
    async def table_exists(name: str) -> bool:
        rows = await connections.get("default").execute_query_dict(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?", [name]
        )
        return bool(rows)

    @classmethod
    async def baseline_if_needed(cls, db_url: str) -> None:
        """A database from before migrations: its missing tables made, then stamped with the initial one."""
        await Tortoise.init(config=cls.config(db_url))
        try:
            if await cls.table_exists(MIGRATIONS_TABLE) or not await cls.table_exists(SENTINEL_TABLE):
                return
            await Tortoise.generate_schemas(safe=True)
        finally:
            await connections.close_all()
        await cls.run(db_url, target=f"{APP_LABEL}.{BASELINE_MIGRATION}", fake=True)

    @classmethod
    async def run(cls, db_url: str, target: str | None = None, fake: bool = False) -> None:
        await Tortoise.init(config=cls.config(db_url))
        try:
            await migrate(config=cls.config(db_url), target=target, fake=fake)
        finally:
            await connections.close_all()


class AgentDatabase:
    """Opening and closing the agent's own database."""

    @staticmethod
    async def init_db(db_url: str = "sqlite://agent.db") -> None:
        """Migrated on the connection it is left open on, which is what keeps an in-memory one."""
        await AgentSchema.baseline_if_needed(db_url)
        await Tortoise.init(config=AgentSchema.config(db_url))
        await migrate(config=AgentSchema.config(db_url))

    @staticmethod
    async def close_db() -> None:
        await Tortoise.close_connections()
