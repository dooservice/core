"""A database with the project's modules and no records, for the AI and nothing else.

Its own role owns it with a password made for this build, so the credentials the AI
holds open this database only: never the environment's, never production. Reached
through pgdog like every other database, and dropped with its role when the build ends.
"""

from __future__ import annotations

import secrets

from ...bootstrap.pgdog import PgDogConfig
from ...bootstrap.postgres import PostgresProvisioning
from .constants import PASSWORD_BYTES
from .names import BuildNames


class ScratchDatabase:
    def __init__(self, postgres: PostgresProvisioning, pgdog: PgDogConfig, names: BuildNames) -> None:
        self.postgres = postgres
        self.pgdog = pgdog
        self.names = names
        self.password = secrets.token_urlsafe(PASSWORD_BYTES)

    async def create(self) -> None:
        await self.drop()
        await self.postgres.sql(f"CREATE ROLE {self.names.role} WITH LOGIN PASSWORD '{self.password}'")
        await self.postgres.sql(f"CREATE DATABASE {self.names.database} OWNER {self.names.role}")
        await self.pgdog.add_database(self.names.database, self.names.role, self.password)

    async def drop(self) -> None:
        await self.pgdog.remove_database(self.names.database, self.names.role)
        await self.postgres.deprovision_environment(self.names.database, self.names.role)
