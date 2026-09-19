"""A photograph of one environment's configuration, taken through the bridge.

What it holds is every record of every model the catalogue knows, named as Odoo names
them and read with archived records included — without those, a record that was archived
and one that was deleted look the same, and only one of them can be repeated elsewhere.

Two photographs of the same environment, taken before and after somebody worked in it, are
what a pass is made of. Nothing here interprets them: this only looks.
"""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import json

import msgspec

from ..bridge import BridgeSession
from ..errors import BridgeVerbFailedError
from .catalog import ConfigCatalog

SNAPSHOT_PAGE = 200
INACTIVE_CONTEXT = {"active_test": False}


class ModelRows(msgspec.Struct):
    model: str
    rows: list[dict] = msgspec.field(default_factory=list)
    relations: dict[str, str] = msgspec.field(default_factory=dict)
    captured: list[str] = msgspec.field(default_factory=list)


class ConfigSnapshot(msgspec.Struct):
    """What was there, and what could not be looked at.

    `missing` is as much a part of the photograph as the rows: a model the catalogue knows
    and this database does not have is not an error, it is a module nobody installed, and
    the diff has to tell the difference between that and a model that came back empty.
    """

    database: str
    odoo_version: str
    taken_at: datetime
    modules: list[str] = msgspec.field(default_factory=list)
    models: dict[str, ModelRows] = msgspec.field(default_factory=dict)
    missing: list[str] = msgspec.field(default_factory=list)
    digest: str = ""

    @property
    def records(self) -> int:
        return sum(len(held.rows) for held in self.models.values())


class ModelView:
    def __init__(self, held: ModelRows) -> None:
        self.rows = held.rows
        self.relations = held.relations
        self.captured = held.captured
        self.by_id = {row["id"]: row for row in held.rows}


class SnapshotView:
    """A snapshot with its records reachable by id, which is how references are followed."""

    def __init__(self, snapshot: ConfigSnapshot) -> None:
        self.snapshot = snapshot
        self.models = {name: ModelView(held) for name, held in snapshot.models.items()}

    @property
    def modules(self) -> list[str]:
        return self.snapshot.modules

    @property
    def missing(self) -> list[str]:
        return self.snapshot.missing


class ConfigSnapshotReader:
    """Takes the photograph, one model at a time, through a bridge that may only read."""

    def __init__(self, bridge: BridgeSession, catalog: ConfigCatalog | None = None) -> None:
        self.bridge = bridge
        self.catalog = catalog or ConfigCatalog.for_version(bridge.odoo_version)

    async def take(self) -> ConfigSnapshot:
        snapshot = ConfigSnapshot(
            database=self.bridge.spec.database,
            odoo_version=self.bridge.odoo_version,
            taken_at=datetime.now(UTC),
        )
        snapshot.modules = await self.installed()
        for spec in self.catalog.models:
            held = await self.rows_of(spec.model, spec.fields, spec.keys, list(spec.domain))
            if held is None:
                snapshot.missing.append(spec.model)
                continue
            snapshot.models[spec.model] = held
        snapshot.digest = self.digest(snapshot)
        return snapshot

    async def installed(self) -> list[str]:
        answer = await self.bridge.call("modules")
        return sorted(row["name"] for row in answer["rows"] if row["state"] == "installed")

    async def rows_of(
        self, model: str, fields: tuple[str, ...], keys: tuple[tuple[str, ...], ...], domain: list
    ) -> ModelRows | None:
        described = await self.described(model)
        if described is None:
            return None
        wanted = self.wanted(described, fields, keys)
        rows = await self.paged(model, wanted, domain)
        await self.name_them(model, rows)
        relations = {name: described[name]["relation"] for name in wanted if described[name].get("relation")}
        return ModelRows(model=model, rows=rows, relations=relations, captured=wanted)

    async def described(self, model: str) -> dict | None:
        try:
            answer = await self.bridge.call("fields", model=model)
        except BridgeVerbFailedError as error:
            if error.kind in ("unknown_model", "withheld_model"):
                return None
            raise
        return {row["name"]: row for row in answer["rows"]}

    @staticmethod
    def wanted(described: dict, fields: tuple[str, ...], keys: tuple[tuple[str, ...], ...]) -> list[str]:
        asked = list(fields) + [field for key in keys for field in key] + ["active"]
        seen = {name for name in asked if name in described and described[name].get("stored")}
        return sorted(seen)

    async def paged(self, model: str, fields: list[str], domain: list) -> list[dict]:
        rows: list[dict] = []
        while True:
            answer = await self.bridge.call(
                "search_read",
                model=model,
                domain=domain,
                fields=fields,
                limit=SNAPSHOT_PAGE,
                offset=len(rows),
                order="id",
                context=INACTIVE_CONTEXT,
            )
            rows.extend(answer["rows"])
            if not answer["truncated"] or not answer["rows"]:
                return rows

    async def name_them(self, model: str, rows: list[dict]) -> None:
        if not rows:
            return
        answer = await self.bridge.call("xmlids", model=model)
        named = {int(record_id): xml_id for record_id, xml_id in answer["rows"].items()}
        for row in rows:
            row["xml_id"] = named.get(row["id"], "")

    @staticmethod
    def digest(snapshot: ConfigSnapshot) -> str:
        """One line that changes when anything captured changed.

        Comparing two digests is how the platform knows a session left the configuration
        exactly as it found it, without reading a single row twice.
        """
        material = {
            name: [{field: row[field] for field in sorted(row)} for row in held.rows]
            for name, held in sorted(snapshot.models.items())
        }
        material["__modules__"] = snapshot.modules
        return hashlib.sha256(json.dumps(material, sort_keys=True, default=str).encode()).hexdigest()
