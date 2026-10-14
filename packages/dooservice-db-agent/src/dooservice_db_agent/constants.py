"""How the agent's own database names its models and keeps track of its migrations."""

from __future__ import annotations

APP_LABEL = "models"
MIGRATIONS_MODULE = "dooservice_db_agent.migrations"
MIGRATIONS_TABLE = "tortoise_migrations"
BASELINE_MIGRATION = "0001_initial"
SENTINEL_TABLE = "environments"
