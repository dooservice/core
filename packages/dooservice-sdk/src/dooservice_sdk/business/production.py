"""How production is set up, read from its database: one section at a time.

A section this Odoo does not have — no automations installed, a payment table under its
older name — is noted as unavailable and the rest is still read. Nothing here selects a
business record: only configuration, how many rows each model holds, and how they are
spread by state, type or configuration, counted.
"""

from __future__ import annotations

import logging

from . import queries
from .custom_queries import CustomQueries
from .errors import ReadOnlyQueryError
from .psql import ReadOnlyPsql
from .usage_queries import UsageQueries

log = logging.getLogger(__name__)


class ProductionReading:
    def __init__(self, psql: ReadOnlyPsql) -> None:
        self.psql = psql
        self.sections: dict[str, list[dict]] = {}
        self.unavailable: list[str] = []

    async def section(self, name: str, variants: tuple[str, ...]) -> list[dict]:
        try:
            rows = await self.psql.first(*variants)
        except ReadOnlyQueryError as error:
            log.info("reading: %s not read: %s", name, error)
            self.unavailable.append(name)
            rows = []
        self.sections[name] = rows
        return rows

    async def read(self, custom_modules: list[str]) -> ProductionReading:
        await self.section("modules", queries.MODULES)
        await self.section("models", queries.MODELS)
        await self.section("companies", queries.COMPANIES)
        await self.section("users", queries.USERS)
        await self.section("payments", queries.PAYMENTS)
        await self.section("mail_servers", queries.MAIL_SERVERS)
        await self.section("incoming_mail", queries.INCOMING_MAIL)
        custom = CustomQueries(custom_modules)
        await self.section("automations", custom.automations())
        await self.section("crons", custom.crons())
        await self.section("fields", custom.fields())
        await self.section("actions", custom.actions())
        await self.section("groups", custom.groups())
        await self.section("rules", custom.rules())
        for name, variants in UsageQueries.dimensions() + UsageQueries.settings():
            await self.section(name, variants)
        return self

    def rows(self, name: str) -> list[dict]:
        return self.sections.get(name, [])
