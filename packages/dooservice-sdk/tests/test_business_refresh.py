"""A reading of production becoming the facts and the reading the panel shows.

The first reading has nothing to compare with; from the second on, the counts of what was
added, removed and changed travel with the result, and the earlier facts stay in history.
"""

from __future__ import annotations

from pathlib import Path

import msgspec

from dooservice_protocol import ConfigOrigin, ReadingResult
from dooservice_sdk.business.refresh import ReadingRefresh
from dooservice_sdk.business.service import BusinessService
from dooservice_sdk.business.store import BusinessStore

from .business_checkout import PROJECT, Checkout
from .business_production import FIELDS, BusinessProduction


async def test_the_first_reading_writes_the_facts_and_the_reading(tmp_path: Path) -> None:
    result = await ReadingRefresh(BusinessProduction(), tmp_path).run(PROJECT, Checkout.make(tmp_path), "manual")
    store = BusinessStore(tmp_path, PROJECT)
    facts = store.read(store.facts)["facts"]

    assert facts["module:acme_sales"]["origin"] == "own"
    assert facts["module:sale_order_type"]["origin"] == "submodule"
    assert facts["module:sale_order_type"]["repository"] == "github.com/oca/sale"
    assert facts["module:sale"]["origin"] == "odoo"
    assert facts["code:acme_sales"]["overrides"] == ["sale.order.action_confirm"]
    assert "model:res.bank" not in facts, "a model with no rows says nothing about the business"
    assert "automations" in result.unavailable
    assert result.changes == {}
    assert result.models == {"account.move": 120, "sale.order": 4200}
    assert msgspec.convert(store.read(store.reading), ReadingResult) == result
    assert store.index.read_text().startswith("# This project's production")
    assert BusinessService(BusinessProduction(), tmp_path).reading(PROJECT) == result


async def test_the_second_reading_says_what_changed_and_keeps_the_first(tmp_path: Path) -> None:
    environment = Checkout.make(tmp_path)
    await ReadingRefresh(BusinessProduction(fields=[]), tmp_path).run(PROJECT, environment, "nightly")

    result = await ReadingRefresh(BusinessProduction(), tmp_path).run(PROJECT, environment, "deploy")

    store = BusinessStore(tmp_path, PROJECT)
    assert result.changes == {"added": 1, "removed": 0, "changed": 0}
    assert store.read(store.changes)["added"] == ["field:sale.order.x_channel"]
    assert len(list(store.history.glob("*.json"))) == 1


async def test_what_was_made_by_hand_is_listed_outside_the_modules(tmp_path: Path) -> None:
    changed = [{**FIELDS[0], "modules": ["studio_customization"]}]

    result = await ReadingRefresh(BusinessProduction(fields=changed), tmp_path).run(
        PROJECT, Checkout.make(tmp_path), "manual"
    )

    outside = {(item.kind, item.name): item.origin for item in result.outside}
    assert outside[("field", "Channel")] == ConfigOrigin.STUDIO
    assert outside[("partner_category", "Wholesale")] == ConfigOrigin.MANUAL
    assert ("journal", "Customer Invoices") not in outside
