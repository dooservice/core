"""Asking one Odoo database what is making it big.

Read-only, and deliberately so: this reports, it does not clean. Deleting rows from an
Odoo database is a decision with consequences the platform cannot see — a `mail_message`
somebody still needs, an attachment a custom module points at — and the honest split is
that we say what we found and the person who knows the business decides.

Everything is asked through `psql` in the Postgres container, the same route the size
measurement already takes. No new connection, no credentials to hold.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from dooservice_models import POSTGRES_CONTAINER_NAME, POSTGRES_SUPERUSER

from .checks import CHECKS, TOP_TABLES_SQL

if TYPE_CHECKING:
    from dooservice_docker import DockerClient

log = logging.getLogger(__name__)

#: `psql` separates columns with this under `-tA`. Chosen over parsing aligned output,
#: which breaks the first time a table name is long enough to wrap.
SEPARATOR = "|"


class DatabaseHealth:
    def __init__(self, docker: DockerClient) -> None:
        self.docker = docker

    async def of(self, database: str) -> dict:
        """The report: what the database weighs, what is heaviest, and what is known
        to grow on its own.

        A database that cannot be reached comes back as an empty report rather than an
        exception. This is a screen somebody opened out of curiosity; it should say
        "could not read this" and leave the rest of the page alone.
        """
        if not database:
            return {"database": "", "reachable": False, "tables": [], "findings": []}

        try:
            tables = await self.top_tables(database)
            findings = await self.findings(database)
        except Exception:
            log.exception("could not inspect %s", database)
            return {"database": database, "reachable": False, "tables": [], "findings": []}

        return {
            "database": database,
            "reachable": True,
            "total_bytes": await self.total_bytes(database),
            "tables": tables,
            "findings": findings,
        }

    async def total_bytes(self, database: str) -> int:
        output = await self.query(database, f"SELECT pg_database_size('{database}')")
        return int(output[0][0]) if output and output[0] and output[0][0] else 0

    async def top_tables(self, database: str) -> list[dict]:
        """The heaviest tables, by what they occupy on disk rather than by row count.

        `pg_total_relation_size` includes indexes and toast, which is what actually
        fills the disk — a table with three columns and eight indexes is not small.
        """
        return [
            {"name": row[0], "bytes": int(row[1]), "rows": int(row[2])}
            for row in await self.query(database, TOP_TABLES_SQL)
            if len(row) >= 3
        ]

    async def findings(self, database: str) -> list[dict]:
        """The named problems, skipping every table this database does not have.

        Odoo installs differ by version and by which modules are on. Asking about
        `queue_job` on a database without OCA's queue module is not an error worth
        reporting, it is a question that does not apply.
        """
        found = []
        for check in CHECKS:
            if not await self.table_exists(database, check.table):
                continue
            rows = await self.query(database, check.sql)
            count = int(rows[0][0]) if rows and rows[0] and rows[0][0] else 0
            if count >= check.threshold:
                found.append({"code": check.code, "table": check.table, "count": count})
        return found

    async def table_exists(self, database: str, table: str) -> bool:
        rows = await self.query(database, f"SELECT to_regclass('public.{table}') IS NOT NULL")
        return bool(rows and rows[0] and rows[0][0] == "t")

    async def query(self, database: str, sql: str) -> list[list[str]]:
        """Runs one statement and returns its rows, already split into columns.

        `-tA` drops the header and the alignment padding; `--no-psqlrc` keeps a
        server's own psql configuration from adding anything to the output.
        """
        result = await self.docker.run_command(
            POSTGRES_CONTAINER_NAME,
            ["psql", "--no-psqlrc", "-U", POSTGRES_SUPERUSER, "-d", database, "-tAF", SEPARATOR, "-c", sql],
        )
        if result.exit_code != 0:
            raise RuntimeError(f"query failed on {database}: {result.output.strip()}")
        return [line.split(SEPARATOR) for line in result.output.splitlines() if line.strip()]
