"""The database user an AI case reads an environment with.

The environment's own user owns its database and can do anything to it. A case never gets
that user: it gets a second one that can read and nothing else, so a mistake in the
runner — or in what the model asks of it — cannot change a single row. Postgres enforces
it, not the runner: the role has no write privileges at all, and its transactions start
read only on top of that.

Some tables are withheld even from reading. Password hashes, API keys, mail and payment
credentials and system parameters answer no business question and would be worth stealing.

It is made sure of before every turn rather than once. Installing a module creates tables
the role must be able to read, and a new payment or mail module creates exactly the kind
that must stay withheld, so granting and withholding are both repeated each time.
The password is derived from the environment's own, so nothing new has to be stored.
"""

from __future__ import annotations

import hashlib
import re

import msgspec

from dooservice_docker import DockerClient
from dooservice_models.constants import (
    CASE_READ_ONLY_POOL_SIZE,
    CASE_READ_ONLY_ROLE_PREFIX,
    CASE_VISIBLE_USER_COLUMNS,
    CASE_WITHHELD_TABLES,
    POSTGRES_CONTAINER_NAME,
    POSTGRES_SUPERUSER,
)

from ..bootstrap.pgdog import PgDogConfig
from ..errors import CaseDatabaseError

IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
READ_ONLY_STATEMENT_TIMEOUT = "30s"


class ReaderCredentials(msgspec.Struct, frozen=True):
    user:     str
    password: str


class ReadOnlyRole:
    def __init__(self, docker: DockerClient, pgdog: PgDogConfig) -> None:
        self.docker = docker
        self.pgdog = pgdog

    @staticmethod
    def name_for(owner: str) -> str:
        return CASE_READ_ONLY_ROLE_PREFIX + owner.split("_", 1)[-1]

    @staticmethod
    def password_for(owner_password: str) -> str:
        return hashlib.blake2b(owner_password.encode(), digest_size=24, person=b"dooservice-ro").hexdigest()

    @staticmethod
    def cluster_statements(database: str, reader: ReaderCredentials) -> list[str]:
        attributes = f"LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '{reader.password}'"
        return [
            (
                f"DO $$ BEGIN "
                f"IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{reader.user}') THEN "
                f"ALTER ROLE {reader.user} WITH {attributes}; "
                f"ELSE "
                f"CREATE ROLE {reader.user} WITH {attributes}; "
                f"END IF; END $$"
            ),
            f"ALTER ROLE {reader.user} SET default_transaction_read_only = on",
            f"ALTER ROLE {reader.user} SET statement_timeout = '{READ_ONLY_STATEMENT_TIMEOUT}'",
            f"GRANT CONNECT ON DATABASE {database} TO {reader.user}",
        ]

    @staticmethod
    def database_statements(owner: str, reader: ReaderCredentials) -> list[str]:
        withheld = ", ".join(f"'{table}'" for table in CASE_WITHHELD_TABLES)
        visible = ", ".join(CASE_VISIBLE_USER_COLUMNS)
        return [
            f"GRANT USAGE ON SCHEMA public TO {reader.user}",
            f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {reader.user}",
            f"ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA public GRANT SELECT ON TABLES TO {reader.user}",
            (
                f"DO $$ DECLARE withheld text; BEGIN "
                f"FOREACH withheld IN ARRAY ARRAY[{withheld}] LOOP "
                f"IF to_regclass('public.' || withheld) IS NOT NULL THEN "
                f"EXECUTE format('REVOKE ALL ON public.%I FROM {reader.user}', withheld); "
                f"END IF; END LOOP; "
                f"IF to_regclass('public.res_users') IS NOT NULL THEN "
                f"EXECUTE 'GRANT SELECT ({visible}) ON public.res_users TO {reader.user}'; "
                f"END IF; END $$"
            ),
        ]

    async def ensure(self, database: str, owner: str, owner_password: str) -> ReaderCredentials:
        for identifier in (database, owner):
            if not IDENTIFIER.match(identifier):
                raise CaseDatabaseError(f"{identifier!r} is not a name this agent will put in SQL")
        reader = ReaderCredentials(user=self.name_for(owner), password=self.password_for(owner_password))
        for statement in self.cluster_statements(database, reader):
            await self.execute("postgres", statement)
        for statement in self.database_statements(owner, reader):
            await self.execute(database, statement)
        await self.pgdog.add_reader(database, reader.user, reader.password, CASE_READ_ONLY_POOL_SIZE)
        return reader

    async def forget(self, owner: str) -> None:
        """Run after the database is dropped, which takes the role's grants with it."""
        await self.execute("postgres", f"DROP ROLE IF EXISTS {self.name_for(owner)}")

    async def execute(self, database: str, statement: str) -> None:
        result = await self.docker.run_command(
            POSTGRES_CONTAINER_NAME,
            ["psql", "--no-psqlrc", "-v", "ON_ERROR_STOP=1", "-U", POSTGRES_SUPERUSER, "-d", database, "-c", statement],
        )
        if result.exit_code != 0:
            raise CaseDatabaseError(result.output.strip() or f"psql exited {result.exit_code}")
