"""What changed in a database, including what the catalogue cannot repeat.

A photograph only looks where it was told to. This looks everywhere: every table that
records when its rows were last written, counted since a moment. What comes back and is
not in the catalogue is exactly what a pass would have left out in silence — an
automation somebody added, a view somebody inherited, a report somebody edited.

Asked with SQL rather than through the ORM on purpose. It is a count over every table,
it needs no business meaning, and it has to work on a database whose Odoo is not even
running.
"""

from __future__ import annotations

import json

import msgspec

from dooservice_models import POSTGRES_CONTAINER_NAME, POSTGRES_SUPERUSER

WITH_WRITE_DATE = """
SELECT table_name AS name
FROM information_schema.columns
WHERE column_name = 'write_date' AND table_schema = 'public'
"""


class ModelChange(msgspec.Struct):
    model: str
    table: str
    changed: int
    captured: bool


class SweepReport(msgspec.Struct):
    """What moved, split by whether the catalogue knows how to repeat it."""

    since: str
    captured: list[ModelChange] = msgspec.field(default_factory=list)
    uncaptured: list[ModelChange] = msgspec.field(default_factory=list)

    @property
    def complete(self) -> bool:
        return not self.uncaptured


class ConfigSweep:
    def __init__(self, docker, catalog) -> None:
        self.docker = docker
        self.catalog = catalog
        self.tables = {model.model.replace(".", "_"): model.model for model in catalog.models}

    async def since(self, database: str, moment: str) -> SweepReport:
        report = SweepReport(since=moment)
        for table in await self.with_write_date(database):
            changed = await self.changed(database, table, moment)
            if not changed:
                continue
            known = self.tables.get(table)
            entry = ModelChange(
                model=known or table.replace("_", "."), table=table, changed=changed, captured=bool(known)
            )
            (report.captured if known else report.uncaptured).append(entry)
        return report

    async def with_write_date(self, database: str) -> list[str]:
        rows = await self.query(database, WITH_WRITE_DATE)
        return sorted({row["name"] for row in rows})

    async def changed(self, database: str, table: str, moment: str) -> int:
        """One table, one count. A table that cannot be read is a table that did not move.

        Odoo leaves views and inherited relations in the same schema, and a query that
        died on one of them would take the whole sweep with it.
        """
        try:
            rows = await self.query(database, f"SELECT count(*) AS changed FROM {table} WHERE write_date > '{moment}'")
        except RuntimeError:
            return 0
        return int(rows[0]["changed"]) if rows else 0

    async def query(self, database: str, sql: str) -> list[dict]:
        statement = f"SELECT coalesce(json_agg(row_to_json(q)), '[]') FROM ({sql}) q"
        result = await self.docker.run_command(
            POSTGRES_CONTAINER_NAME,
            ["psql", "--no-psqlrc", "-U", POSTGRES_SUPERUSER, "-d", database, "-tA", "-c", statement],
        )
        if result.exit_code != 0:
            raise RuntimeError(result.output.strip())
        return json.loads(result.output.strip() or "[]")
