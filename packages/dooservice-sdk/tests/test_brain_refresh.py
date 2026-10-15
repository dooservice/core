"""A reading of production becoming the brain's facts, and the next one saying what changed.

The first reading has nothing to compare with and writes no memory. From the second on,
what somebody made in Odoo's screens is remembered, a deploy is remembered with its
commit, and a reviewed process standing on a fact that changed is marked to review.
"""

from __future__ import annotations

from pathlib import Path

from dooservice_protocol import ProcessState
from dooservice_sdk.brain.memory import BrainMemory
from dooservice_sdk.brain.processes import BrainProcesses
from dooservice_sdk.brain.refresh import BrainRefresh
from dooservice_sdk.brain.store import BrainStore

from .brain_checkout import PROJECT, Checkout
from .brain_production import FIELDS, BrainProduction


async def test_the_first_reading_writes_the_facts_and_no_memory(tmp_path: Path) -> None:
    summary = await BrainRefresh(BrainProduction(), tmp_path).run(PROJECT, Checkout.make(tmp_path), "manual")
    store = BrainStore(tmp_path, PROJECT)
    facts = store.read(store.facts)["facts"]

    assert facts["module:acme_sales"]["origin"] == "own"
    assert facts["module:sale_order_type"]["origin"] == "submodule"
    assert facts["module:sale_order_type"]["repository"] == "github.com/oca/sale"
    assert facts["module:sale"]["origin"] == "odoo"
    assert facts["code:acme_sales"]["overrides"] == ["sale.order.action_confirm"]
    assert facts["code:acme_sales"]["fields"] == ["sale.order.channel:Char"]
    assert "model:res.bank" not in facts, "a model with no rows says nothing about the business"
    assert "automations" in summary["unavailable"]
    assert BrainMemory(store).entries() == []
    assert store.index.read_text().startswith("# Brain of this project")


async def test_what_was_made_in_odoo_since_the_last_reading_is_remembered(tmp_path: Path) -> None:
    environment = Checkout.make(tmp_path)
    await BrainRefresh(BrainProduction(fields=[]), tmp_path).run(PROJECT, environment, "nightly")

    await BrainRefresh(BrainProduction(), tmp_path).run(PROJECT, environment, "deploy")

    entries = BrainMemory(BrainStore(tmp_path, PROJECT)).entries(newest_first=False)
    assert [(entry["kind"], entry.get("subject")) for entry in entries] == [
        ("fact_changed", "field:sale.order.x_channel"),
        ("deployment", None),
    ]
    assert entries[1]["commit"] == "4f1c2a9"


async def test_a_reviewed_process_on_a_changed_fact_is_marked_to_review(tmp_path: Path) -> None:
    environment = Checkout.make(tmp_path)
    store = BrainStore(tmp_path, PROJECT)
    await BrainRefresh(BrainProduction(), tmp_path).run(PROJECT, environment, "manual")
    processes = BrainProcesses(store)
    processes.apply_draft(
        [
            {
                "key": "quote-to-cash",
                "name": "Quote to cash",
                "areas": [],
                "summary": "",
                "steps": [{"title": "Sell", "text": "", "facts": ["field:sale.order.x_channel"]}],
            }
        ],
        "en",
    )
    processes.review("quote-to-cash", "Ana")
    processes.save()
    changed = [{**FIELDS[0], "type": "selection"}]

    summary = await BrainRefresh(BrainProduction(fields=changed), tmp_path).run(PROJECT, environment, "nightly")

    process = BrainProcesses(store).find("quote-to-cash")
    assert process["state"] == ProcessState.STALE
    assert process["changed_facts"] == ["field:sale.order.x_channel"]
    assert summary["changes"] == {"added": 0, "removed": 0, "changed": 1}
