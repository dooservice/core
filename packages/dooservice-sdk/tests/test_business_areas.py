"""The facts folded per area: what is used, how many point at each configuration, and its origin."""

from __future__ import annotations

from dooservice_protocol import Area, ConfigKind, ConfigOrigin
from dooservice_sdk.business.areas import AreaFacts
from dooservice_sdk.business.facts import FactsBuilder
from dooservice_sdk.business.production import ProductionReading
from dooservice_sdk.business.psql import ReadOnlyPsql

from .business_production import BusinessProduction

FACTS = {
    "model:sale.order": {
        "kind": "model",
        "name": "Sales Order",
        "rows": 40,
        "usage": {"state": {"sale": 40}, "team_id": {"Wholesale": 30, "Counter": 10}},
    },
    "model:account.move": {
        "kind": "model",
        "name": "Journal Entry",
        "rows": 120,
        "usage": {"journal_id": {"Customer Invoices": 120}},
    },
    "model:account.asset": {"kind": "model", "name": "Asset", "rows": 0},
    "module:sale": {"kind": "module", "name": "Sales", "origin": "odoo", "application": True},
    "module:acme_sales": {"kind": "module", "name": "Acme", "origin": "own", "application": False},
    "setting:account.journal:1": {
        "kind": "setting",
        "name": "Customer Invoices",
        "model": "account.journal",
        "type": "sale",
        "modules": ["account"],
    },
    "setting:res.partner.category:3": {
        "kind": "setting",
        "name": "Wholesale",
        "model": "res.partner.category",
        "modules": [],
    },
    "setting:stock.location:9": {"kind": "setting", "name": "Virtual", "model": "stock.location", "usage": "view"},
    "field:sale.order.x_channel": {"kind": "field", "name": "Channel", "model": "sale.order", "manual": True},
}


def test_usage_is_the_counted_models_and_their_distinct_configuration() -> None:
    areas, _ = AreaFacts(FACTS).build()

    by_area = {area.area: area for area in areas}
    assert [area.area for area in areas] == [Area.INVOICING, Area.SALES]
    assert by_area[Area.SALES].records == 40
    assert [(bullet.label, bullet.count) for bullet in by_area[Area.SALES].usage] == [
        ("Sales Order", 40),
        ("sales teams", 2),
    ]
    assert Area.ACCOUNTING not in by_area, "a model with no rows makes no area"


def test_configuration_carries_its_kind_origin_and_how_many_point_at_it() -> None:
    areas, _ = AreaFacts(FACTS).build()

    by_area = {area.area: area for area in areas}
    journal = by_area[Area.INVOICING].config[0]
    assert (journal.kind, journal.name, journal.value, journal.origin, journal.count) == (
        ConfigKind.JOURNAL,
        "Customer Invoices",
        "sale",
        ConfigOrigin.MODULE,
        120,
    )
    category = by_area[Area.SALES].config[0]
    assert (category.kind, category.origin, category.count) == (ConfigKind.PARTNER_CATEGORY, ConfigOrigin.MANUAL, 0)
    assert Area.INVENTORY not in by_area, "a location that is not internal is Odoo's plumbing"


def test_what_no_module_brought_is_listed_outside() -> None:
    _, outside = AreaFacts(FACTS).build()

    assert [(item.kind, item.name, item.value, item.origin) for item in outside] == [
        (ConfigKind.FIELD, "Channel", "sale.order", ConfigOrigin.MANUAL),
        (ConfigKind.PARTNER_CATEGORY, "Wholesale", "", ConfigOrigin.MANUAL),
    ]


def test_the_spread_of_records_reaches_the_facts_and_corrects_the_estimate() -> None:
    reading = ProductionReading(ReadOnlyPsql(BusinessProduction(), "acme"))
    reading.sections = {
        "usage:sale.order:state": [{"model": "sale.order", "dimension": "state", "value": "sale", "rows": 40}],
        "setting:account.journal": [
            {"model": "account.journal", "id": 1, "name": {"en_US": "Invoices"}, "type": "sale", "modules": ["account"]}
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
        "modules": ["account"],
    }
