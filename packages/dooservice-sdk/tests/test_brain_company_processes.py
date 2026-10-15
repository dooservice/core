"""The processes describe how this company works: what holds records, how it is spread, what is set up.

An installed module nobody uses is not a process of the company; a draft that stands on
one only is dropped. The spread of records by state, journal or plan reaches the model,
and a redraft from scratch leaves no stale draft behind, while what was reviewed stays.
"""

from __future__ import annotations

import json
from pathlib import Path

from dooservice_sdk.brain.evidence import ProcessEvidence
from dooservice_sdk.brain.facts import FactsBuilder
from dooservice_sdk.brain.processes import BrainProcesses
from dooservice_sdk.brain.production import ProductionReading
from dooservice_sdk.brain.psql import ReadOnlyPsql

from .brain_production import BrainProduction
from .brain_provider import Provider, Server

FACTS = {
    "model:sale.order": {"kind": "model", "name": "Sales Order", "rows": 40, "usage": {"state": {"sale": 40}}},
    "model:account.asset": {"kind": "model", "name": "Asset", "rows": 0},
    "module:account_asset": {"kind": "module", "name": "Assets", "origin": "odoo"},
    "setting:account.journal:1": {"kind": "setting", "name": "Customer Invoices", "model": "account.journal"},
}
USED = {"key": "subscriptions", "name": "Subscriptions", "steps": [{"title": "Sell", "facts": ["model:sale.order"]}]}
UNUSED = {"key": "assets", "name": "Assets", "steps": [{"title": "Register", "facts": ["module:account_asset"]}]}


def test_a_process_standing_only_on_what_nobody_uses_is_dropped() -> None:
    evidence = ProcessEvidence(FACTS)

    assert evidence.stands(USED)
    assert not evidence.stands(UNUSED)
    assert not evidence.stands({"steps": [{"facts": ["model:account.asset"]}]})


async def test_the_model_is_told_to_describe_this_company_with_its_usage(tmp_path: Path) -> None:
    server = Server(tmp_path)
    server.provider = Provider({"processes": [USED, UNUSED]})
    server.store.write(server.store.facts, {"facts": FACTS})

    result = await server.draft(only_changed=False)

    sent = json.loads(server.provider.requests[0].content)
    assert "not a description of Odoo" in sent["system"]
    assert '"usage": {"state": {"sale": 40}}' in sent["messages"][0]["content"]
    assert [process["key"] for process in BrainProcesses(server.store).all] == ["subscriptions"]
    assert result["drafted"] == 1


async def test_a_redraft_from_scratch_forgets_stale_drafts_and_keeps_reviewed(tmp_path: Path) -> None:
    server = Server(tmp_path)
    server.provider = Provider({"processes": [USED]})
    server.store.write(server.store.facts, {"facts": FACTS})
    stale = {"key": "bank", "name": "Bank", "state": "draft", "steps": []}
    reviewed = {"key": "payroll", "name": "Payroll", "state": "reviewed", "steps": []}
    server.store.write(server.store.processes, {"processes": [stale, reviewed]})

    await server.draft(only_changed=False)

    question = json.loads(server.provider.requests[0].content)["messages"][0]["content"]
    assert "Describe every process anew" in question
    assert "payroll" in question
    assert '"bank"' not in question
    assert {process["key"] for process in BrainProcesses(server.store).all} == {"subscriptions", "payroll"}


def test_the_spread_of_records_reaches_the_model_and_corrects_its_estimate() -> None:
    reading = ProductionReading(ReadOnlyPsql(BrainProduction(), "acme"))
    reading.sections = {
        "usage:sale.order:state": [{"model": "sale.order", "dimension": "state", "value": "sale", "rows": 40}],
        "setting:account.journal": [
            {"model": "account.journal", "id": 1, "name": {"en_US": "Invoices"}, "type": "sale"}
        ],
    }

    facts = FactsBuilder(reading, {}, {}).build()

    assert facts["model:sale.order"]["usage"] == {"state": {"sale": 40}}
    assert facts["model:sale.order"]["rows"] == 40
    assert facts["setting:account.journal:1"] == {
        "kind": "setting",
        "name": "Invoices",
        "model": "account.journal",
        "type": "sale",
    }
