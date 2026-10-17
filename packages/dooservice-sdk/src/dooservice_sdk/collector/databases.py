"""Databases and roles of environments nobody owns, and their entries in the pooler.

`db_`, `usr_` and the former `ro_` end with the first eight hex of an environment's id. A
`verify_` database is a restore test cut off halfway. Each is old enough before it goes:
the age is read from the files PostgreSQL made it with.
"""

from __future__ import annotations

import time
from typing import Protocol

from dooservice_protocol import LeftoverKind, Removed

from .constants import (
    DATABASE_PREFIX,
    FORMER_ROLE_PREFIX,
    HEX_DIGITS,
    MINIMUM_AGE_SECONDS,
    ROLE_PREFIX,
    SHORT_ID_LENGTH,
    VERIFY_PREFIX,
)
from .owners import Owners

AGES = (
    "SELECT datname, extract(epoch FROM (pg_stat_file('base/' || oid || '/PG_VERSION')).modification)::bigint, "
    "pg_database_size(oid) FROM pg_database WHERE datname LIKE 'db\\_%' OR datname LIKE 'verify\\_%'"
)
ROLES = "SELECT rolname FROM pg_roles WHERE rolname LIKE 'usr\\_%' OR rolname LIKE 'ro\\_%'"


class Postgres(Protocol):
    async def rows(self, query: str) -> list[list[str]]: ...
    async def deprovision_environment(self, database: str, role: str) -> None: ...
    async def drop_database(self, database: str) -> None: ...
    async def drop_role(self, role: str) -> None: ...


class Pooler(Protocol):
    def database_names(self) -> list[str]: ...
    async def remove_database(self, database: str, user: str) -> None: ...


class DatabaseLeftovers:
    def __init__(self, pg: Postgres, pgdog: Pooler) -> None:
        self.pg = pg
        self.pgdog = pgdog

    async def present(self) -> set[str]:
        """The environments this server has a database of, by the short of their id."""
        return {
            name.removeprefix(DATABASE_PREFIX)
            for name, _, _ in await self.databases()
            if name.startswith(DATABASE_PREFIX)
        }

    async def databases(self) -> list[tuple[str, int, int]]:
        return [(row[0], int(row[1]), int(row[2])) for row in await self.pg.rows(AGES) if len(row) == 3]

    async def collect(self, owners: Owners) -> list[Removed]:
        removed: list[Removed] = []
        settled = time.time() - MINIMUM_AGE_SECONDS
        shorts = owners.shorts
        for name, made, size in await self.databases():
            short = name.removeprefix(DATABASE_PREFIX)
            ours = name.startswith(DATABASE_PREFIX) and self.is_short(short) and short not in shorts
            if (ours or name.startswith(VERIFY_PREFIX)) and made < settled:
                if ours:
                    await self.pg.deprovision_environment(name, ROLE_PREFIX + short)
                else:
                    await self.pg.drop_database(name)
                removed.append(Removed(kind=LeftoverKind.DATABASE, name=name, freed_bytes=size))
        for name in await self.pooled():
            short = name.removeprefix(DATABASE_PREFIX)
            if self.is_short(short) and short not in shorts:
                await self.pgdog.remove_database(name, ROLE_PREFIX + short)
                removed.append(Removed(kind=LeftoverKind.POOLER, name=name))
        for (role,) in await self.pg.rows(ROLES):
            short = role.removeprefix(ROLE_PREFIX).removeprefix(FORMER_ROLE_PREFIX)
            if self.is_short(short) and short not in shorts and not await self.owns_objects(role):
                await self.pg.drop_role(role)
                removed.append(Removed(kind=LeftoverKind.ROLE, name=role))
        return removed

    @staticmethod
    def is_short(text: str) -> bool:
        """The first eight hex of an environment id, and nothing a person would name a database."""
        return len(text) == SHORT_ID_LENGTH and set(text) <= HEX_DIGITS

    async def pooled(self) -> list[str]:
        return [name for name in self.pgdog.database_names() if name.startswith(DATABASE_PREFIX)]

    async def owns_objects(self, role: str) -> bool:
        """A role that still owns a database is left: its database goes first, in a later round."""
        return bool(
            await self.pg.rows(
                f"SELECT 1 FROM pg_database d JOIN pg_roles r ON r.oid = d.datdba WHERE r.rolname = '{role}'"
            )
        )
