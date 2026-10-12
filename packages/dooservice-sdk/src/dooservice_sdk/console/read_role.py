"""A database user of one production console session's own, that can only read.

Created when the session opens, with a password nobody else has, given `SELECT` on the
environment's tables and nothing more, and served by PgDog; dropped, with everything it
was granted, when the session ends. A console on production connects as it, so without
changes allowed it cannot write whatever tool it uses: the database says no.

Odoo 19 deletes one marker row of `ir_config_parameter` each time it loads, and fails
to load if it cannot. The role may delete that row and no other: row security on that
table, which never applies to the table's owner, the environment's own user.
"""

from __future__ import annotations

import contextlib
import secrets

from ..bootstrap.pgdog import PgDogConfig
from ..bootstrap.postgres import PostgresProvisioning

READ_ROLE_PREFIX = "console_ro_"
READ_ROLE_POOL = 3
STARTUP_MARKER = "base.partially_updated_database"


class ConsoleReadRole:
    def __init__(self, pg: PostgresProvisioning, pgdog: PgDogConfig) -> None:
        self.pg = pg
        self.pgdog = pgdog

    @staticmethod
    def name_of(session_id: str) -> str:
        return READ_ROLE_PREFIX + "".join(c for c in session_id.lower() if c.isalnum())[:32]

    async def create(self, session_id: str, database: str) -> tuple[str, str]:
        """The role, after taking away any an earlier run left with the same name."""
        role, password = self.name_of(session_id), secrets.token_hex(24)
        await self.drop_quietly(session_id, database)
        await self.pg.sql(f"CREATE ROLE {role} WITH LOGIN NOINHERIT PASSWORD '{password}'")
        await self.pg.sql(f"ALTER ROLE {role} SET default_transaction_read_only = on")
        await self.pg.sql(f"GRANT CONNECT ON DATABASE {database} TO {role}")
        grants = (
            f"GRANT USAGE ON SCHEMA public TO {role}; "
            f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {role}; "
            f"GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO {role}"
        )
        await self.pg.sql(grants, database=database)
        startup = (
            f"GRANT DELETE ON ir_config_parameter TO {role}; "
            "ALTER TABLE ir_config_parameter ENABLE ROW LEVEL SECURITY; "
            f"CREATE POLICY {role}_read ON ir_config_parameter FOR SELECT TO {role} USING (true); "
            f"CREATE POLICY {role}_startup ON ir_config_parameter FOR DELETE TO {role} USING (key = '{STARTUP_MARKER}')"
        )
        await self.pg.sql(startup, database=database)
        await self.pgdog.add_user(database, role, password, READ_ROLE_POOL)
        return role, password

    async def drop(self, session_id: str, database: str) -> None:
        role = self.name_of(session_id)
        await self.pgdog.remove_user(database, role)
        await self.pg.sql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = '{role}'")
        policies = (
            f"DROP POLICY IF EXISTS {role}_read ON ir_config_parameter; "
            f"DROP POLICY IF EXISTS {role}_startup ON ir_config_parameter"
        )
        await self.pg.sql(policies, database=database)
        await self.pg.sql(f"DROP OWNED BY {role}", database=database)
        await self.pg.sql(f"REVOKE ALL ON DATABASE {database} FROM {role}")
        await self.pg.sql(f"DROP ROLE IF EXISTS {role}")

    async def drop_quietly(self, session_id: str, database: str) -> None:
        with contextlib.suppress(RuntimeError):
            await self.drop(session_id, database)
