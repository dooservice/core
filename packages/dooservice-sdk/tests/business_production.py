"""A production database for the reading's tests, answering by which table a query asks about."""

from __future__ import annotations

import json

from dooservice_models import ExecResult

from .offline_docker import OfflineDocker

MODULES = [
    {"name": "sale", "version": "19.0.1.0", "application": True, "title": {"en_US": "Sales"}},
    {"name": "acme_sales", "version": "19.0.1.0", "application": False, "title": "Acme sales"},
    {
        "name": "sale_order_type",
        "version": "19.0.1.0",
        "application": False,
        "title": "Sale order types",
    },
]
MODELS = [
    {"model": "sale.order", "name": {"en_US": "Sales Order"}, "state": "base", "rows": 4200},
    {"model": "x_visit", "name": "Visit", "state": "manual", "rows": 0},
    {"model": "res.bank", "name": "Bank", "state": "base", "rows": 0},
]
FIELDS = [
    {
        "model": "sale.order",
        "name": "x_channel",
        "type": "char",
        "relation": None,
        "label": {"en_US": "Channel"},
        "state": "manual",
        "modules": [],
        "email": "somebody@customer.example",
    },
]


class BusinessProduction(OfflineDocker):
    def __init__(self, fields: list[dict] | None = None) -> None:
        super().__init__()
        self.answers = {
            "FROM ir_module_module": MODULES,
            "FROM ir_model m LEFT JOIN pg_class": MODELS,
            "FROM ir_model_fields": FIELDS if fields is None else fields,
            "FROM res_company": [{"id": 1, "name": "Acme", "currency": "USD", "country": "US"}],
            "FROM res_users": [{"internal": 12, "portal": 40}],
            "FROM sale_order t LEFT JOIN crm_team": [
                {"model": "sale.order", "dimension": "team_id", "value": "Wholesale", "rows": 30},
                {"model": "sale.order", "dimension": "team_id", "value": "Counter", "rows": 10},
            ],
            "FROM account_journal t": [
                {
                    "model": "account.journal",
                    "id": 1,
                    "name": {"en_US": "Customer Invoices"},
                    "type": "sale",
                    "modules": ["account"],
                },
            ],
            "FROM res_partner_category t": [
                {"model": "res.partner.category", "id": 3, "name": "Wholesale", "modules": []},
            ],
            "FROM account_move t LEFT JOIN account_journal": [
                {"model": "account.move", "dimension": "journal_id", "value": "Customer Invoices", "rows": 120},
            ],
            "GRANT SELECT (%I)": [],
        }
        self.commands: list[list[str]] = []

    async def run_command(
        self, container_id: str, command: list[str], environment: dict[str, str] | None = None
    ) -> ExecResult:
        self.commands.append(command)
        for fragment, rows in self.answers.items():
            if fragment in command[-1]:
                return ExecResult(exit_code=0, output=json.dumps(rows))
        return ExecResult(exit_code=1, output='ERROR:  relation "base_automation" does not exist')
