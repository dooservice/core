"""What counts as configuration in an Odoo database, and how each record is named.

This is the one place that decides what a snapshot looks at, and it is deliberately data
rather than logic: adding Odoo 20 is adding a catalogue, not changing how diffs are built.
It carries nothing of any country and nothing of any industry — `account.tax` and
`account.journal` are as true in Lima as in Bogotá, and what an IGV is belongs in the
playbook of whoever implants it.

A model is in here only when a record of it can be named across two databases without an
id. Views, automations and inherited reports have no such name yet, so they are left out
on purpose: the session sweep reports that they changed, and a person decides, which beats
capturing them wrongly.
"""

from __future__ import annotations

from enum import StrEnum
from typing import ClassVar

import msgspec


class Risk(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


RISK_ORDER = (Risk.LOW, Risk.MEDIUM, Risk.HIGH)


class ConfigModel(msgspec.Struct, frozen=True):
    """One model worth capturing, with the names a record of it answers to.

    `keys` are tried in order and the first that names exactly one record wins, which is
    how a company is found by its tax number where it has one and by its name where it
    does not. A record that no key names is not guessed at: it leaves the pass as a step
    for a person.

    `domain` narrows a model to the part of it that is configuration. Every field of every
    model lives in `ir.model.fields`, and only the ones somebody added by hand are worth
    photographing.

    More than one key is not belt and braces: an account is named by its code, except in
    Odoo 19 where the code is held per company somewhere else and reads as empty, and then
    its name and company have to do.
    """

    model: str
    fields: tuple[str, ...]
    keys: tuple[tuple[str, ...], ...]
    order: int
    risk: Risk = Risk.MEDIUM
    archivable: bool = False
    label: str = ""
    domain: tuple = ()

    def named_by(self, row: dict) -> tuple[tuple[str, ...], ...]:
        return tuple(key for key in self.keys if all(row.get(field) not in (None, False, "") for field in key))


#: System parameters that say *which database this is*, not how it is configured.
#: They differ between any two databases by definition — a clone gets its own secret, its
#: own uuid and the address it answers on — so photographing them turns every comparison
#: into noise, and repeating one in production is actively harmful: `database.uuid` is the
#: identity Odoo's services key off, and `web.base.url` is every link the customer sends.
INSTANCE_PARAMETERS: tuple[str, ...] = (
    "database.secret",
    "database.uuid",
    "database.create_date",
    "database.expiration_date",
    "database.expiration_reason",
    "database.enterprise_code",
    "database.is_neutralized",
    "web.base.url",
    "web.base.url.freeze",
    "report.url",
)


BASE_MODELS: tuple[ConfigModel, ...] = (
    ConfigModel(
        model="res.company",
        fields=("name", "vat", "currency_id", "country_id", "street", "city", "phone", "email", "company_registry"),
        keys=(("vat",), ("name",)),
        order=10,
        risk=Risk.MEDIUM,
        label="Companies",
    ),
    ConfigModel(
        model="res.lang",
        fields=("code", "name", "active", "date_format", "decimal_point", "thousands_sep"),
        keys=(("code",),),
        order=20,
        risk=Risk.LOW,
        label="Languages",
    ),
    ConfigModel(
        model="res.currency",
        fields=("name", "symbol", "active", "rounding", "position"),
        keys=(("name",),),
        order=30,
        risk=Risk.LOW,
        label="Currencies",
    ),
    ConfigModel(
        model="decimal.precision",
        fields=("name", "digits"),
        keys=(("name",),),
        order=40,
        risk=Risk.MEDIUM,
        label="Decimal precision",
    ),
    ConfigModel(
        model="uom.category",
        fields=("name",),
        keys=(("name",),),
        order=50,
        risk=Risk.LOW,
        label="Unit categories",
    ),
    ConfigModel(
        model="uom.uom",
        fields=("name", "category_id", "factor", "uom_type", "rounding", "active"),
        keys=(("name", "category_id"), ("name",)),
        order=60,
        risk=Risk.MEDIUM,
        archivable=True,
        label="Units of measure",
    ),
    ConfigModel(
        model="res.groups",
        fields=("name", "category_id", "comment"),
        keys=(("name", "category_id"),),
        order=70,
        risk=Risk.HIGH,
        label="Access groups",
    ),
    ConfigModel(
        model="ir.sequence",
        fields=("name", "code", "prefix", "suffix", "padding", "number_increment", "implementation", "company_id"),
        keys=(("code", "company_id"), ("code",), ("name", "company_id")),
        order=80,
        risk=Risk.MEDIUM,
        label="Sequences",
    ),
    ConfigModel(
        model="account.account",
        fields=("code", "name", "account_type", "reconcile", "company_id", "active"),
        keys=(("code", "company_id"), ("code",), ("name", "company_id")),
        order=90,
        risk=Risk.HIGH,
        archivable=True,
        label="Chart of accounts",
    ),
    ConfigModel(
        model="account.tax.group",
        fields=("name", "company_id", "sequence"),
        keys=(("name", "company_id"), ("name",)),
        order=100,
        risk=Risk.MEDIUM,
        label="Tax groups",
    ),
    ConfigModel(
        model="account.tax",
        fields=(
            "name",
            "type_tax_use",
            "amount",
            "amount_type",
            "price_include",
            "tax_group_id",
            "company_id",
            "active",
        ),
        keys=(("name", "type_tax_use", "company_id"), ("name", "type_tax_use")),
        order=110,
        risk=Risk.HIGH,
        archivable=True,
        label="Taxes",
    ),
    ConfigModel(
        model="account.journal",
        fields=("name", "code", "type", "company_id", "currency_id", "active"),
        keys=(("code", "company_id"), ("code",)),
        order=120,
        risk=Risk.HIGH,
        archivable=True,
        label="Journals",
    ),
    ConfigModel(
        model="account.payment.term",
        fields=("name", "note", "company_id", "active"),
        keys=(("name", "company_id"), ("name",)),
        order=130,
        risk=Risk.MEDIUM,
        archivable=True,
        label="Payment terms",
    ),
    ConfigModel(
        model="account.fiscal.position",
        fields=("name", "company_id", "auto_apply", "country_id", "active"),
        keys=(("name", "company_id"), ("name",)),
        order=140,
        risk=Risk.MEDIUM,
        archivable=True,
        label="Fiscal positions",
    ),
    ConfigModel(
        model="product.category",
        fields=("name", "parent_id", "property_cost_method", "property_valuation"),
        keys=(("complete_name",), ("name", "parent_id")),
        order=150,
        risk=Risk.MEDIUM,
        label="Product categories",
    ),
    ConfigModel(
        model="product.pricelist",
        fields=("name", "currency_id", "company_id", "active", "discount_policy"),
        keys=(("name", "company_id"), ("name",)),
        order=160,
        risk=Risk.MEDIUM,
        archivable=True,
        label="Pricelists",
    ),
    ConfigModel(
        model="stock.warehouse",
        fields=("name", "code", "company_id", "reception_steps", "delivery_steps", "active"),
        keys=(("code", "company_id"), ("code",)),
        order=170,
        risk=Risk.HIGH,
        archivable=True,
        label="Warehouses",
    ),
    ConfigModel(
        model="stock.location",
        fields=("complete_name", "usage", "company_id", "scrap_location", "active"),
        keys=(("complete_name", "company_id"), ("complete_name",)),
        order=180,
        risk=Risk.MEDIUM,
        archivable=True,
        label="Stock locations",
    ),
    ConfigModel(
        model="ir.config_parameter",
        fields=("key", "value"),
        keys=(("key",),),
        order=190,
        risk=Risk.MEDIUM,
        label="System parameters",
        domain=(("key", "not in", list(INSTANCE_PARAMETERS)),),
    ),
    ConfigModel(
        model="ir.model.fields",
        fields=("model", "name", "field_description", "ttype", "relation", "required", "store"),
        keys=(("model", "name"),),
        order=200,
        risk=Risk.HIGH,
        label="Custom fields",
        domain=(("state", "=", "manual"),),
    ),
)


class ConfigCatalog:
    """The models one version of Odoo is read through.

    Every version so far reads the same, which is why there is one list and a place to
    say otherwise. When Odoo 20 renames something, it gets an entry here and nothing else
    in the platform learns about it.
    """

    overrides: ClassVar[dict[int, tuple[ConfigModel, ...]]] = {}

    def __init__(self, version: int, models: tuple[ConfigModel, ...]) -> None:
        self.version = version
        self.models = tuple(sorted(models, key=lambda model: model.order))
        self.by_name = {model.model: model for model in self.models}

    @classmethod
    def for_version(cls, version: str) -> ConfigCatalog:
        major = int(str(version).split(".", 1)[0].split("-", 1)[0])
        return cls(major, cls.overrides.get(major, BASE_MODELS))

    def knows(self, model: str) -> bool:
        return model in self.by_name

    def of(self, model: str) -> ConfigModel:
        return self.by_name[model]

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(model.model for model in self.models)

    @staticmethod
    def worst(risks) -> Risk:
        found = [risk for risk in risks if risk]
        return max(found, key=RISK_ORDER.index) if found else Risk.LOW
