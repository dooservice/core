"""The verbs a bridge answers, and the only things it knows how to do.

This module runs inside a container built from the environment's own image, with Odoo's
ORM in front of it, so it imports nothing from dooservice and nothing from PyPI: the
standard library and what `odoo shell` would have handed it are all there is.

Read verbs and write verbs are separate classes, and a session builds the table for its
mode. A bridge opened to read has no entry for `create`, so asking for one is refused by
name before anything reaches the database — and what stops a bug rather than a request is
the transaction the payload opens around every call, which in read mode is read only.
"""

from __future__ import annotations

import datetime
from typing import Any


class VerbError(Exception):
    """A refusal with a machine-readable reason.

    The kind is what the caller branches on — `not_found`, `ambiguous`, `unknown_model` —
    and travels back over the wire, so a natural key that matches two records reads as
    that rather than as a stack trace.
    """

    def __init__(self, kind: str, message: str) -> None:
        self.kind = kind
        self.message = message
        super().__init__(f"{kind}: {message}")


class Limits:
    """What a bridge refuses to do however it is asked.

    Sent by the agent when the bridge starts rather than written here, because the same
    numbers are already constants on the other side and two copies of a limit are one too
    many.
    """

    def __init__(
        self,
        max_rows: int = 200,
        max_groups: int = 100,
        secret_hints: tuple[str, ...] = (),
        withheld_models: tuple[str, ...] = (),
        withheld_fields: dict[str, tuple[str, ...]] | None = None,
        callable_methods: tuple[str, ...] = (),
    ) -> None:
        self.max_rows = max_rows
        self.max_groups = max_groups
        self.secret_hints = tuple(secret_hints)
        self.withheld_models = tuple(withheld_models)
        self.withheld_fields = withheld_fields or {}
        self.callable_methods = tuple(callable_methods)

    @classmethod
    def from_dict(cls, payload: dict) -> Limits:
        return cls(
            max_rows=int(payload.get("max_rows", 200)),
            max_groups=int(payload.get("max_groups", 100)),
            secret_hints=tuple(payload.get("secret_hints", ())),
            withheld_models=tuple(payload.get("withheld_models", ())),
            withheld_fields={model: tuple(names) for model, names in payload.get("withheld_fields", {}).items()},
            callable_methods=tuple(payload.get("callable_methods", ())),
        )


class Withholding:
    """The fields a read never returns, whoever asks.

    Two rules rather than one list. The named ones are the fields of Odoo's own models
    that hold credentials, and the hints catch the same thing in a module nobody here has
    heard of: a field called `stripe_secret_key` is withheld because of what it is called,
    not because somebody remembered to add it.
    """

    def __init__(self, limits: Limits) -> None:
        self.limits = limits

    def model_refused(self, model: str) -> bool:
        return model in self.limits.withheld_models

    def secret(self, model: str, field: str) -> bool:
        if field in self.limits.withheld_fields.get(model, ()):
            return True
        lowered = field.lower()
        return any(hint in lowered for hint in self.limits.secret_hints)

    def keep(self, model: str, names) -> list[str]:
        return [name for name in names if not self.secret(model, name)]


class Plain:
    """Whatever the ORM returned, in something JSON can carry.

    Dates become the strings a person reads and a machine parses, binary is dropped rather
    than encoded — nobody is reading an attachment through here — and a tuple from a
    many2one stays the pair of id and label the ORM gave.
    """

    @classmethod
    def value(cls, value):
        if isinstance(value, (datetime.datetime, datetime.date)):
            return value.isoformat()
        if isinstance(value, bytes):
            return None
        if isinstance(value, (list, tuple)):
            return [cls.value(item) for item in value]
        if isinstance(value, dict):
            return {key: cls.value(item) for key, item in value.items()}
        return value


class ReadVerbs:
    """Everything a bridge can be asked when it may not change anything."""

    CONTEXT_KEYS = ("active_test", "lang")

    def __init__(self, limits: Limits) -> None:
        self.limits = limits
        self.withholding = Withholding(limits)
        self.env: Any = None

    def bind(self, env) -> None:
        self.env = env

    def table(self) -> dict:
        return {
            "ping": self.ping,
            "models": self.models,
            "fields": self.fields,
            "search_read": self.search_read,
            "read_group": self.read_group,
            "modules": self.modules,
            "xmlid": self.xmlid,
            "xmlids": self.xmlids,
        }

    def ping(self) -> dict:
        return {"pong": True}

    def records(self, model: str, context: dict | None = None):
        """The model, with only the context keys a caller is allowed to set.

        `active_test` is the one that matters: without it an archived record simply stops
        appearing, and a snapshot cannot tell what was archived from what was deleted.
        Everything else in an Odoo context can change what a write does, so nothing else
        gets through.
        """
        if self.withholding.model_refused(model):
            raise VerbError("withheld_model", f"{model} is never read through the bridge")
        if model not in self.env:
            raise VerbError("unknown_model", f"{model} does not exist in this database")
        records = self.env[model]
        allowed = {key: value for key, value in (context or {}).items() if key in self.CONTEXT_KEYS}
        return records.with_context(**allowed) if allowed else records

    def stored_fields(self, model: str) -> list[str]:
        described = self.records(model).fields_get()
        names = [
            name
            for name, spec in described.items()
            if spec.get("store") and spec.get("type") not in ("binary", "one2many", "many2many")
        ]
        return self.withholding.keep(model, names)

    def models(self, query: str = "") -> dict:
        domain = [("transient", "=", False)]
        if query:
            domain = ["&", ("transient", "=", False), "|", ("model", "ilike", query), ("name", "ilike", query)]
        found = self.env["ir.model"].search_read(domain, ["model", "name"], limit=self.limits.max_rows, order="model")
        rows = [row for row in found if not self.withholding.model_refused(row["model"])]
        return {"rows": Plain.value(rows), "truncated": len(found) >= self.limits.max_rows}

    def fields(self, model: str) -> dict:
        described = self.records(model).fields_get()
        rows = [
            {
                "name": name,
                "label": spec.get("string", ""),
                "type": spec.get("type", ""),
                "relation": spec.get("relation", ""),
                "stored": bool(spec.get("store")),
                "required": bool(spec.get("required")),
                "readonly": bool(spec.get("readonly")),
                "selection": Plain.value(spec.get("selection")) if spec.get("selection") else None,
            }
            for name, spec in sorted(described.items())
            if not self.withholding.secret(model, name)
        ]
        return {"model": model, "rows": rows}

    def search_read(
        self,
        model: str,
        domain: list | None = None,
        fields: list | None = None,
        order: str = "",
        limit: int = 0,
        offset: int = 0,
        context: dict | None = None,
    ) -> dict:
        records = self.records(model, context)
        wanted = self.withholding.keep(model, fields) if fields else self.stored_fields(model)
        capped = min(limit or self.limits.max_rows, self.limits.max_rows)
        rows = records.search_read(domain or [], wanted, offset=offset, limit=capped, order=order or "id")
        total = records.search_count(domain or [])
        return {"rows": Plain.value(rows), "total": total, "truncated": total > offset + len(rows)}

    def read_group(
        self,
        model: str,
        domain: list | None = None,
        group_by: list | None = None,
        measures: list | None = None,
        limit: int = 0,
        context: dict | None = None,
    ) -> dict:
        records = self.records(model, context)
        grouping = group_by or []
        capped = min(limit or self.limits.max_groups, self.limits.max_groups)
        asked = self.withholding.keep(model, measures or [])
        groups = records.read_group(domain or [], asked, grouping, limit=capped, lazy=False)
        return {"groups": Plain.value(groups), "truncated": len(groups) >= capped}

    def modules(self, names: list | None = None) -> dict:
        domain = [("state", "!=", "uninstallable")]
        if names:
            domain = [("name", "in", list(names))]
        rows = self.env["ir.module.module"].search_read(
            domain, ["name", "shortdesc", "state", "latest_version"], order="name", limit=self.limits.max_rows
        )
        return {"rows": Plain.value(rows)}

    def xmlids(self, model: str, ids: list | None = None) -> dict:
        """Every external id one model has, in one question.

        A snapshot needs the names of a few hundred records and asking one at a time turns
        a second into a minute.
        """
        domain: list = [("model", "=", model)]
        if ids:
            domain.append(("res_id", "in", list(ids)))
        found = self.env["ir.model.data"].search_read(domain, ["module", "name", "res_id"], limit=0, order="res_id")
        return {"model": model, "rows": {row["res_id"]: f"{row['module']}.{row['name']}" for row in found}}

    def xmlid(self, xml_id: str = "", model: str = "", record_id: int = 0) -> dict:
        if xml_id:
            module, _, name = xml_id.partition(".")
            found = self.env["ir.model.data"].search_read(
                [("module", "=", module), ("name", "=", name)], ["model", "res_id"], limit=1
            )
            if not found:
                raise VerbError("not_found", f"{xml_id} is not in this database")
            return {"xml_id": xml_id, "model": found[0]["model"], "id": found[0]["res_id"]}
        record = self.records(model).browse(record_id)
        if not record.exists():
            raise VerbError("not_found", f"{model} {record_id} does not exist")
        return {"model": model, "id": record_id, "xml_id": record.get_external_id().get(record_id, "")}


class WriteVerbs(ReadVerbs):
    """What is added once a bridge is allowed to change the database it is bound to.

    Every one of these reaches a record by its natural key rather than by an id, because
    the id a rehearsal saw on a clone is not the id production has, and a step that writes
    to the wrong record is worse than one that refuses to run.
    """

    def table(self) -> dict:
        table = super().table()
        table.update(
            {
                "resolve_key": self.resolve_key,
                "peek": self.peek,
                "create": self.create,
                "write": self.write,
                "archive": self.archive,
                "restore": self.restore,
                "install_modules": self.install_modules,
            }
        )
        return table

    def resolve_key(self, model: str, key: dict, archived: bool = False) -> dict:
        records = self.records(model, {"active_test": False} if archived else None)
        if "xml_id" in key:
            found = self.xmlid(xml_id=key["xml_id"])
            if found["model"] != model:
                raise VerbError("mismatch", f"{key['xml_id']} points at {found['model']}, not {model}")
            return {"id": found["id"], "xml_id": key["xml_id"]}
        domain = [(field, "=", self.lookup(value)) for field, value in key.items()]
        matches = records.search(domain, limit=2)
        if not matches:
            raise VerbError("not_found", f"no {model} matches {key}")
        if len(matches) > 1:
            raise VerbError("ambiguous", f"{key} matches more than one {model}")
        return {"id": matches.id, "xml_id": matches.get_external_id().get(matches.id, "")}

    def lookup(self, value):
        if isinstance(value, dict) and "lookup" in value:
            target = value["lookup"]
            return self.resolve_key(target["model"], target["key"])["id"]
        return value

    def resolved(self, values: dict) -> dict:
        prepared = {}
        for field, value in values.items():
            if isinstance(value, list):
                prepared[field] = [self.lookup(item) for item in value]
            else:
                prepared[field] = self.lookup(value)
        return prepared

    def snapshot(self, record, model: str, names) -> dict:
        """What the fields being written hold right now, and nothing else.

        The identifier comes back on its own in every answer, so leaving it out here keeps
        a diff to what actually changed: a review screen showing `id` unchanged on every
        row teaches the reader to skim.
        """
        readable = self.withholding.keep(model, [name for name in names if name != "id"])
        if not readable:
            return {}
        read = dict(record.read(readable)[0])
        read.pop("id", None)
        return Plain.value(read)

    def locate(self, model: str, key: dict | None = None, record_id: int = 0, archived: bool = False):
        if archived:
            return self.records(model, {"active_test": False}).browse(
                self.resolve_key(model, key or {}, archived=True)["id"]
            )
        if record_id:
            record = self.records(model).browse(record_id)
            if not record.exists():
                raise VerbError("not_found", f"{model} {record_id} does not exist")
            return record
        return self.records(model).browse(self.resolve_key(model, key or {})["id"])

    def peek(self, model: str, key: dict | None = None, fields: list | None = None) -> dict:
        """What a record holds right now, or that it is not there.

        Asked before production is written to, of every record a pass is about to touch:
        a value that already moved since the pass was captured is somebody else's work,
        and stepping on it silently is the one thing this whole path exists to prevent.
        """
        try:
            record = self.locate(model, key, archived=True)
        except VerbError as error:
            if error.kind in ("not_found", "ambiguous"):
                return {"found": False, "reason": error.kind, "values": {}}
            raise
        values = self.snapshot(record, model, fields or [])
        if "active" in record.fields_get():
            values["active"] = bool(record.active)
        return {"found": True, "id": record.id, "values": values}

    def create(self, model: str, values: dict) -> dict:
        record = self.records(model).create(self.resolved(values))
        return {
            "id": record.id,
            "xml_id": record.get_external_id().get(record.id, ""),
            "after": self.snapshot(record, model, values.keys()),
        }

    def write(self, model: str, key: dict | None = None, record_id: int = 0, values: dict | None = None) -> dict:
        changing = values or {}
        record = self.locate(model, key, record_id)
        before = self.snapshot(record, model, changing.keys())
        record.write(self.resolved(changing))
        return {"id": record.id, "before": before, "after": self.snapshot(record, model, changing.keys())}

    def archive(self, model: str, key: dict | None = None, record_id: int = 0) -> dict:
        record = self.locate(model, key, record_id)
        if "active" not in record.fields_get():
            raise VerbError("not_archivable", f"{model} has no active field, so it cannot be archived")
        record.write({"active": False})
        return {"id": record.id, "archived": True}

    def restore(self, model: str, key: dict | None = None) -> dict:
        """An archive, undone. What a rollback needs and nothing else uses."""
        record = self.locate(model, key, archived=True)
        if "active" not in record.fields_get():
            raise VerbError("not_archivable", f"{model} has no active field, so it cannot be restored")
        record.write({"active": True})
        return {"id": record.id, "restored": True}

    def install_modules(self, names: list) -> dict:
        modules = self.env["ir.module.module"].search([("name", "in", list(names))])
        missing = sorted(set(names) - set(modules.mapped("name")))
        if missing:
            raise VerbError("unknown_module", f"not available in this database: {', '.join(missing)}")
        pending = modules.filtered(lambda module: module.state != "installed")
        if pending:
            pending.button_immediate_install()
        return {
            "installed": sorted(pending.mapped("name")),
            "already_installed": sorted((modules - pending).mapped("name")),
            "registry_reloaded": bool(pending),
        }


class TestVerbs(WriteVerbs):
    """The verbs a test script uses, in a transaction that is always rolled back.

    `call` is the one worth being careful about: it is how a script confirms a quotation
    instead of describing what confirming means, and it is also the one place a model name
    and a method name could become arbitrary code. The method has to be in the list the
    agent sent when the bridge started, and nothing else runs.
    """

    def table(self) -> dict:
        table = super().table()
        table.update({"call": self.call, "expect": self.expect, "expect_count": self.expect_count})
        return table

    def call(
        self, model: str, method: str, key: dict | None = None, record_id: int = 0, args: list | None = None
    ) -> dict:
        if method not in self.limits.callable_methods:
            raise VerbError("method_not_allowed", f"{method} is not one of the methods this bridge may call")
        record = self.locate(model, key, record_id)
        outcome = getattr(record, method)(*(args or []))
        readable = isinstance(outcome, (dict, list, str, int, float, bool))
        return {"id": record.id, "returned": Plain.value(outcome) if readable else None}

    def value_at(self, record, path: str):
        current = record
        for step in path.split("."):
            if current is False or current is None:
                return None
            current = getattr(current, step)
        if hasattr(current, "_name"):
            return current.display_name if len(current) == 1 else [item.display_name for item in current]
        return Plain.value(current)

    def expect(
        self,
        model: str,
        field: str,
        key: dict | None = None,
        record_id: int = 0,
        equals=None,
        contains=None,
        at_least=None,
        at_most=None,
        tolerance: float = 0.0,
    ) -> dict:
        actual = self.value_at(self.locate(model, key, record_id), field)
        checks = {"equals": equals, "contains": contains, "at_least": at_least, "at_most": at_most}
        asked = {name: value for name, value in checks.items() if value is not None}
        if not asked:
            raise VerbError("empty_expectation", f"nothing was asked of {model}.{field}")
        return {"ok": self.holds(actual, asked, tolerance), "actual": actual, "expected": asked, "field": field}

    def expect_count(
        self,
        model: str,
        domain: list | None = None,
        equals=None,
        at_least=None,
        at_most=None,
        context: dict | None = None,
    ) -> dict:
        actual = self.records(model, context).search_count(domain or [])
        checks = {"equals": equals, "at_least": at_least, "at_most": at_most}
        asked = {name: value for name, value in checks.items() if value is not None}
        if not asked:
            raise VerbError("empty_expectation", f"nothing was asked of the count of {model}")
        return {"ok": self.holds(actual, asked, 0.0), "actual": actual, "expected": asked}

    @staticmethod
    def holds(actual, asked: dict, tolerance: float) -> bool:
        for name, expected in asked.items():
            match name:
                case "equals":
                    if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
                        if abs(actual - expected) > tolerance:
                            return False
                    elif actual != expected:
                        return False
                case "contains":
                    if actual is None or expected not in actual:
                        return False
                case "at_least":
                    if actual is None or actual < expected:
                        return False
                case "at_most":
                    if actual is None or actual > expected:
                        return False
        return True


class VerbTable:
    """The verbs a session loads, decided once by its mode."""

    @staticmethod
    def build(mode: str, limits: Limits) -> tuple[ReadVerbs, dict]:
        match mode:
            case "read":
                verbs = ReadVerbs(limits)
            case "test":
                verbs = TestVerbs(limits)
            case "apply":
                verbs = WriteVerbs(limits)
            case _:
                raise VerbError("unknown_mode", f"{mode} is not a bridge mode")
        return verbs, verbs.table()
