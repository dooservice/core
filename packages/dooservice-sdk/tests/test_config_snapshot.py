"""Taking the photograph: what is asked of the bridge, and what is written down.

The reader is short but it is where a snapshot can quietly lie — by stopping at the first
page, by not seeing archived records, or by treating a module nobody installed as an empty
model. Each of those is a test here.
"""

from __future__ import annotations

import msgspec

from dooservice_sdk.configuration import ConfigCatalog, ConfigSnapshotReader
from dooservice_sdk.errors import BridgeVerbFailedError


class FakeBridge:
    """Answers like a bridge, and remembers everything it was asked."""

    def __init__(self, rows: dict, installed: tuple[str, ...] = ("base", "account")) -> None:
        self.rows = rows
        self.installed = installed
        self.asked: list[dict] = []

    class Spec:
        database = "acme"

    spec = Spec()
    odoo_version = "19.0"

    async def call(self, verb: str, **args):
        self.asked.append({"verb": verb, **args})
        match verb:
            case "modules":
                return {"rows": [{"name": name, "state": "installed"} for name in self.installed]}
            case "fields":
                return self.fields(args["model"])
            case "search_read":
                return self.page(args["model"], args.get("offset", 0), args.get("limit", 200))
            case "xmlids":
                return {"model": args["model"], "rows": self.rows.get(args["model"], {}).get("xmlids", {})}
        raise AssertionError(f"unexpected verb {verb}")

    def fields(self, model: str) -> dict:
        held = self.rows.get(model)
        if held is None:
            raise BridgeVerbFailedError("fields", "unknown_model", f"{model} does not exist in this database")
        return {"model": model, "rows": held["fields"]}

    def page(self, model: str, offset: int, limit: int) -> dict:
        held = self.rows[model]["rows"]
        page = held[offset : offset + limit]
        return {"rows": page, "total": len(held), "truncated": offset + len(page) < len(held)}


def described(names: dict) -> list[dict]:
    return [
        {"name": name, "label": name, "type": kind, "relation": relation, "stored": True, "required": False,
         "readonly": False, "selection": None}
        for name, (kind, relation) in names.items()
    ]


def company_rows(count: int = 1) -> dict:
    return {
        "res.company": {
            "fields": described({"name": ("char", ""), "vat": ("char", ""), "active": ("boolean", "")}),
            "rows": [{"id": number, "name": f"Company {number}", "vat": f"200000000{number}", "active": True}
                     for number in range(1, count + 1)],
            "xmlids": {1: "base.main_company"},
        }
    }


def reader(bridge: FakeBridge) -> ConfigSnapshotReader:
    return ConfigSnapshotReader(bridge, ConfigCatalog.for_version("19.0"))


async def test_a_model_that_is_not_installed_is_written_down_as_missing() -> None:
    """An empty model and a model that does not exist mean different things: one is a
    configuration nobody made, the other a module nobody installed."""
    bridge = FakeBridge(company_rows())

    snapshot = await reader(bridge).take()

    assert "res.company" in snapshot.models
    assert "account.journal" in snapshot.missing
    assert snapshot.records == 1


async def test_every_page_is_read_and_not_only_the_first() -> None:
    bridge = FakeBridge(company_rows(count=250))

    snapshot = await reader(bridge).take()

    assert len(snapshot.models["res.company"].rows) == 250
    reads = [asked for asked in bridge.asked if asked["verb"] == "search_read"]
    assert len(reads) == 2
    assert reads[1]["offset"] == 200


async def test_archived_records_are_read_too() -> None:
    """Without this a snapshot cannot tell an archived record from a deleted one."""
    bridge = FakeBridge(company_rows())

    await reader(bridge).take()

    read = next(asked for asked in bridge.asked if asked["verb"] == "search_read")
    assert read["context"] == {"active_test": False}


async def test_the_fields_asked_for_include_the_ones_a_key_is_made_of() -> None:
    bridge = FakeBridge(company_rows())

    await reader(bridge).take()

    read = next(asked for asked in bridge.asked if asked["verb"] == "search_read")
    assert "vat" in read["fields"]
    assert "active" in read["fields"]


async def test_external_ids_are_attached_to_the_records_that_have_one() -> None:
    bridge = FakeBridge(company_rows(count=2))

    snapshot = await reader(bridge).take()

    rows = {row["id"]: row for row in snapshot.models["res.company"].rows}
    assert rows[1]["xml_id"] == "base.main_company"
    assert rows[2]["xml_id"] == ""


async def test_the_digest_answers_whether_anything_changed() -> None:
    """Comparing two lines is how a session that changed nothing is closed without a
    pass, and without reading every row twice."""
    first = await reader(FakeBridge(company_rows())).take()
    same = await reader(FakeBridge(company_rows())).take()

    moved = company_rows()
    moved["res.company"]["rows"][0]["name"] = "Renamed"
    other = await reader(FakeBridge(moved)).take()

    assert first.digest == same.digest
    assert first.digest != other.digest


async def test_a_snapshot_survives_being_written_down_and_read_back() -> None:
    """It is kept on the customer's own server between the two halves of a session."""
    snapshot = await reader(FakeBridge(company_rows())).take()

    restored = msgspec.json.decode(msgspec.json.encode(snapshot), type=type(snapshot))

    assert restored.digest == snapshot.digest
    assert restored.models["res.company"].rows == snapshot.models["res.company"].rows


def test_the_parameters_that_say_which_database_this_is_are_never_photographed() -> None:
    """A clone gets its own secret, its own uuid and its own address.

    Photographing them makes every comparison between two environments read as five
    changes nobody made, and repeating one in production is worse than noise: the uuid is
    the identity Odoo's own services key off, and the base url is every link the customer
    has ever sent out.
    """
    catalog = ConfigCatalog.for_version("19.0")
    parameters = next(spec for spec in catalog.models if spec.model == "ir.config_parameter")

    excluded = dict(zip(("field", "operator", "values"), parameters.domain[0], strict=False))

    assert excluded["field"] == "key"
    assert excluded["operator"] == "not in"
    assert "database.uuid" in excluded["values"]
    assert "web.base.url" in excluded["values"]
    assert "database.is_neutralized" in excluded["values"]
