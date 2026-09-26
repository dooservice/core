"""The three things a configuration session asks of this server.

Reading is the cheap one and the only one that does not involve a model: open a bridge,
ask Odoo four questions, close it. Planning and proposing cost a turn of a model each, and
neither writes anything — what they produce is words and a list of actions for somebody to
approve.
"""

from __future__ import annotations

import logging
from pathlib import Path

import msgspec

from dooservice_docker import DockerClient

from . import tools
from .bridge_open import open_for_reading
from .turn import Outcome, Turn

log = logging.getLogger(__name__)

#: A database nobody has configured still answers with Odoo's own defaults.
UNTOUCHED_COMPANIES = ("My Company", "YourCompany")


class Account(msgspec.Struct):
    """The organization's own account with a provider, for the length of one turn."""

    provider: str = "anthropic"
    api_key:  str = ""
    model:    str = ""


class Reading(msgspec.Struct):
    odoo_version: str = ""
    company:      str = ""
    country:      str = ""
    currency:     str = ""
    language:     str = ""
    modules:      list[str] = msgspec.field(default_factory=list)
    untouched:    bool = False


class SessionService:
    def __init__(self, docker: DockerClient, projects_dir: Path) -> None:
        self.docker = docker
        self.projects_dir = projects_dir

    async def read(self, environment_id: str) -> Reading:
        """What this environment is, asked of Odoo rather than of whoever opens the session.

        Four questions and no model in the middle: the company, what it trades in, which
        modules are installed, and whether anybody has configured it at all.
        """
        bridge = await open_for_reading(self.docker, self.projects_dir, environment_id)
        try:
            company = await self.company(bridge)
            installed = await bridge.call("modules", names=[])
            names = sorted(
                row.get("name", "")
                for row in (installed or {}).get("modules", [])
                if row.get("state") == "installed"
            )
            return Reading(
                odoo_version=bridge.odoo_version,
                company=company.get("name", ""),
                country=company.get("country", ""),
                currency=company.get("currency", ""),
                language=company.get("language", ""),
                modules=names,
                untouched=company.get("name", "") in UNTOUCHED_COMPANIES,
            )
        finally:
            await bridge.close()

    @staticmethod
    async def company(bridge) -> dict:
        """The main company, flattened to the four things a session cares about.

        Relational fields come back as pairs, and their label is what a person would say:
        "Peru" rather than 42.
        """
        rows = await bridge.call(
            "search_read",
            model="res.company",
            domain=[],
            fields=["name", "country_id", "currency_id", "partner_id"],
            limit=1,
        )
        row = (rows or {}).get("records", [{}])[0] if (rows or {}).get("records") else {}
        return {
            "name": row.get("name", ""),
            "country": label(row.get("country_id")),
            "currency": label(row.get("currency_id")),
            "language": "",
        }

    async def plan(self, environment_id: str, purpose: str, reading: dict, account: Account) -> Outcome:
        """The tasks that usually make sense here, so a session opens with something to do."""
        return await self.turn(account).run(
            environment_id,
            {
                "question": PLAN_QUESTION,
                "context": {"purpose": purpose, "reading": reading},
            },
            tools.PLANNING,
        )

    async def propose(
        self,
        environment_id: str,
        purpose: str,
        reading: dict,
        history: list[dict],
        asked: str,
        account: Account,
    ) -> Outcome:
        """One request turned into actions, or a refusal with the reason."""
        return await self.turn(account).run(
            environment_id,
            {
                "question": asked,
                "context": {"purpose": purpose, "reading": reading, "history": history},
            },
            tools.PROPOSING,
        )

    def turn(self, account: Account) -> Turn:
        return Turn(self.docker, self.projects_dir, account)


PLAN_QUESTION = (
    "Look at this environment and propose the tasks that usually have to happen here, "
    "in the order they are done. Phrase each one the way the person would ask for it."
)


def label(pair) -> str:
    """Odoo answers a relation as `[id, label]`, and the label is the half people read."""
    if isinstance(pair, list | tuple) and len(pair) == 2:
        return str(pair[1])
    return ""
