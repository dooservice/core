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

#: What `psql` puts between columns in unaligned mode. Not passed with `-F`: it is
#: already the default, and one flag fewer is one fewer thing to be wrong about on a
#: server nobody can log into to check.
SEPARATOR = "|"


class DatabaseHealth:
    def __init__(self, docker: DockerClient) -> None:
        self.docker = docker

    async def of(self, database: str) -> dict:
        """The report: what the database weighs, what is heaviest, and what is known
        to grow on its own.

        Built in three steps that fail apart rather than together. The size is asked
        of the cluster and needs no connection to the database itself; the tables and
        the checks do. When the second fails the first is still worth showing, and a
        report that says "2.6 GB, and here is why I could not look inside" beats one
        that says nothing at all.

        Whatever went wrong travels back in `error`. This runs on a machine nobody is
        going to log into to read a log, so a failure that only says "could not read
        it" is a failure nobody can act on.
        """
        if not database:
            return self.empty("", "el entorno no tiene base de datos asignada")

        report = {"database": database, "reachable": False, "total_bytes": 0, "tables": [], "findings": []}

        try:
            report["total_bytes"] = await self.total_bytes(database)
        except Exception as error:
            log.exception("could not size %s", database)
            return self.empty(database, str(error))

        try:
            report["tables"] = await self.top_tables(database)
            report["findings"] = await self.findings(database)
            report["reachable"] = True
        except Exception as error:
            log.exception("could not inspect %s", database)
            report["error"] = str(error)

        return report

    @staticmethod
    def empty(database: str, error: str) -> dict:
        return {
            "database": database,
            "reachable": False,
            "total_bytes": 0,
            "tables": [],
            "findings": [],
            "error": error,
        }

    async def total_bytes(self, database: str) -> int:
        """Asked of the cluster rather than of the database.

        `pg_database_size` runs from any database in the same cluster, so this answers
        even when the tenant database refuses a connection — and it is the same query
        the size measurement has been running successfully all along.
        """
        output = await self.query("postgres", f"SELECT pg_database_size('{database}')")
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

        `-t` drops the header, `-A` the alignment padding — and unaligned output
        already separates columns with `|`, so there is no separator to configure.
        `--no-psqlrc` keeps a server's own psql configuration out of the output.

        The error carries psql's own words. It is the difference between "could not
        read the database" and "FATAL: role does not exist", and only one of those
        tells somebody what to do.
        """
        result = await self.docker.run_command(
            POSTGRES_CONTAINER_NAME,
            ["psql", "--no-psqlrc", "-U", POSTGRES_SUPERUSER, "-d", database, "-tA", "-c", sql],
        )
        if result.exit_code != 0:
            raise RuntimeError(result.output.strip() or f"psql exited {result.exit_code}")
        return [line.split(SEPARATOR) for line in result.output.splitlines() if line.strip()]
