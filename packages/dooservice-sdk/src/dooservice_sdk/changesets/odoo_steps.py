"""Carrying out the steps of a change set inside Odoo, with Odoo's own ORM.

This file is not imported by the SDK. It is the input of `odoo shell`, run in a one-shot
container with the environment's image, config and addons, so every write goes through
the same models, onchanges, constraints and computed fields a person clicking would
trigger. Writing SQL would be faster and would silently skip all of that.

Every step is found by a natural key — a code, a name, an XML id — and never by a
database id, because ids on a clone and on production are not the same rows. That is
what lets the exact steps that were rehearsed be repeated on production, and what makes
repeating them harmless: a record that already exists is not created twice.

Three modes. `rehearse` and `apply` carry the steps out and commit each one that
succeeds. `inspect` only reads what each step would find before acting and commits
nothing, which is how production is compared with what the rehearsal saw before a single
row is written.
"""

from __future__ import annotations

import json
from pathlib import Path

import odoo

WORKDIR = Path("/changeset")
COMMITS_ITSELF = frozenset({"install_modules", "update_settings"})
REQUEST_FILE = WORKDIR / "request.json"
RESULT_FILE = WORKDIR / "result.json"


class StepError(Exception):
    """A step that cannot be carried out, said in words a reviewer understands."""


class Records:
    """Finding rows by what they are called rather than by their id."""

    def __init__(self, env) -> None:
        self.env = env

    def model(self, name: str):
        if name not in self.env:
            raise StepError(f"there is no model {name} in this database")
        return self.env[name].with_context(active_test=False)

    def find(self, model_name: str, key: dict):
        if not key:
            raise StepError(f"a key is needed to find a record of {model_name}")
        if "xml_id" in key:
            record = self.env.ref(key["xml_id"], raise_if_not_found=False)
            return record if record else self.model(model_name)
        domain = [(field, "=", value) for field, value in key.items()]
        return self.model(model_name).search(domain, limit=2)

    def one(self, model_name: str, key: dict):
        found = self.find(model_name, key)
        if not found:
            raise StepError(f"no {model_name} matches {key}")
        if len(found) > 1:
            raise StepError(f"more than one {model_name} matches {key}: the key does not identify one record")
        return found

    def values(self, model_name: str, values: dict) -> dict:
        """Turn references written as keys into the ids this database uses.

        An empty set of values is refused: writing nothing succeeds, and a step that
        reports success while changing nothing is worse than one that fails.
        """
        if not values:
            raise StepError(f"there are no values to write on {model_name}: the step says what to change, not how")
        model = self.model(model_name)
        resolved = {}
        for field_name, value in values.items():
            if field_name not in model._fields:
                raise StepError(f"{model_name} has no field {field_name}")
            resolved[field_name] = self.reference(model._fields[field_name], value)
        return resolved

    def reference(self, field, value):
        if isinstance(value, dict) and "key" in value:
            return self.one(field.comodel_name, value["key"]).id
        if isinstance(value, list) and value and all(isinstance(item, dict) and "key" in item for item in value):
            ids = [self.one(field.comodel_name, item["key"]).id for item in value]
            return [(6, 0, ids)]
        return value

    @staticmethod
    def read(record, field_names: list[str]) -> dict:
        if not record or not field_names:
            return {}
        row = record.read(field_names)[0]
        return {name: Records.plain(row.get(name)) for name in field_names}

    @staticmethod
    def plain(value):
        if isinstance(value, tuple) and len(value) == 2:
            return value[1]
        if isinstance(value, (list, tuple)):
            return [Records.plain(item) for item in value]
        if isinstance(value, (str, int, float, bool)) or value is None:
            return value
        return str(value)


class StepRunner:
    """One change set, step by step, stopping at the first that fails.

    Later steps usually depend on earlier ones — the module a setting belongs to has to
    be installed first — so carrying on past a failure would only produce a list of
    failures that all mean the same thing.
    """

    def __init__(self, env, request: dict) -> None:
        self.env = env
        self.mode = request["mode"]
        self.steps = request["steps"]
        self.installed_modules = False

    @property
    def records(self) -> Records:
        return Records(self.env)

    def run(self) -> dict:
        outcomes = []
        failed = False
        for position, step in enumerate(self.steps, 1):
            if failed:
                outcomes.append({"position": position, "ok": False, "detail": "not run: an earlier step failed"})
                continue
            outcome = self.carry_out(position, step)
            outcomes.append(outcome)
            failed = not outcome["ok"]
        if self.mode == "inspect":
            self.env.cr.rollback()
        return {
            "ok": not failed,
            "steps": outcomes,
            "installed_modules": self.installed_modules,
        }

    @property
    def operations(self) -> dict:
        return {
            "install_modules": self.install_modules,
            "update_company":  self.update_company,
            "update_settings": self.update_settings,
            "create_record":   self.create_record,
            "update_record":   self.update_record,
            "archive_records": self.archive_records,
            "merge_records":   self.merge_records,
        }

    def carry_out(self, position: int, step: dict) -> dict:
        operation = step["operation"]
        payload = step.get("payload") or {}
        handler = self.operations.get(operation)
        if handler is None:
            return {"position": position, "ok": False, "detail": f"{operation} is not an operation this can carry out"}
        try:
            if self.mode == "inspect":
                return {"position": position, "ok": True, "before": self.before(operation, payload)}
            before, after, detail = self.guarded(operation, handler, payload)
            self.env.cr.commit()
        except StepError as error:
            self.env.cr.rollback()
            return {"position": position, "ok": False, "detail": str(error)}
        except Exception as error:
            self.env.cr.rollback()
            return {"position": position, "ok": False, "detail": f"{type(error).__name__}: {error}"[:500]}
        return {"position": position, "ok": True, "detail": detail, "before": before, "after": after}

    def guarded(self, operation: str, handler, payload: dict) -> tuple[dict, dict, str]:
        """Run a step so that a failure leaves nothing half-written behind.

        A savepoint does that for data. Installing a module cannot be wrapped in one:
        Odoo commits by itself while it rebuilds the registry, which destroys any
        savepoint around it — and so can saving settings, which installs modules too.
        For those the backup taken before applying is what undoes a failure, which is
        exactly why it is taken.
        """
        if operation in COMMITS_ITSELF:
            return handler(payload)
        with self.env.cr.savepoint():
            return handler(payload)

    def before(self, operation: str, payload: dict) -> dict:
        """What a step would find, read without changing anything."""
        match operation:
            case "install_modules":
                return self.module_states(payload.get("modules", []))
            case "update_company":
                company = self.company(payload)
                return Records.read(company, list(payload.get("values", {})))
            case "update_settings":
                return self.settings_values(list(payload.get("values", {})))
            case "create_record":
                return {"exists": bool(self.records.find(payload["model"], payload.get("key", {})))}
            case "update_record":
                record = self.records.one(payload["model"], payload.get("key", {}))
                return Records.read(record, list(payload.get("values", {})))
            case "archive_records":
                model_name = payload["model"]
                return {"active": [bool(self.records.one(model_name, key).active) for key in payload.get("keys", [])]}
        return {}

    def refresh(self) -> None:
        """Installing a module rebuilds the registry, and the old environment still
        points at the one before it: anything read through it afterwards would not see
        the models that were just installed."""
        self.env = odoo.api.Environment(self.env.cr, odoo.SUPERUSER_ID, {})

    def module_states(self, names: list[str]) -> dict:
        modules = self.env["ir.module.module"].search([("name", "in", names)])
        missing = sorted(set(names) - set(modules.mapped("name")))
        if missing:
            raise StepError(f"these modules are not available on this server: {', '.join(missing)}")
        return {module.name: module.state for module in modules}

    def install_modules(self, payload: dict) -> tuple[dict, dict, str]:
        names = payload.get("modules", [])
        if not names:
            raise StepError("install_modules needs the technical names of the modules")
        before = self.module_states(names)
        pending = self.env["ir.module.module"].search([("name", "in", names), ("state", "!=", "installed")])
        if pending:
            pending.button_immediate_install()
            self.installed_modules = True
            self.refresh()
        after = self.module_states(names)
        not_installed = sorted(name for name, state in after.items() if state != "installed")
        if not_installed:
            raise StepError(f"these modules did not end up installed: {', '.join(not_installed)}")
        return before, after, f"{len(pending)} installed, {len(names) - len(pending)} already were"

    def company(self, payload: dict):
        name = payload.get("company")
        if not name:
            return self.env.company
        return self.records.one("res.company", {"name": name})

    def update_company(self, payload: dict) -> tuple[dict, dict, str]:
        company = self.company(payload)
        values = self.records.values("res.company", payload.get("values", {}))
        before = Records.read(company, list(values))
        company.write(values)
        return before, Records.read(company, list(values)), f"{company.name} updated"

    def settings_values(self, field_names: list[str]) -> dict:
        settings = self.env["res.config.settings"].create({})
        unknown = [name for name in field_names if name not in settings._fields]
        if unknown:
            raise StepError(f"these settings do not exist here: {', '.join(unknown)}")
        return Records.read(settings, field_names)

    def update_settings(self, payload: dict) -> tuple[dict, dict, str]:
        field_names = list(payload.get("values", {}))
        before = self.settings_values(field_names)
        values = self.records.values("res.config.settings", payload.get("values", {}))
        self.env["res.config.settings"].create(values).execute()
        self.refresh()
        return before, self.settings_values(field_names), f"{len(values)} settings saved"

    def create_record(self, payload: dict) -> tuple[dict, dict, str]:
        model_name, key = payload.get("model", ""), payload.get("key", {})
        existing = self.records.find(model_name, key)
        raw = payload.get("values", {})
        values = self.records.values(model_name, raw) if raw else {}
        if existing:
            return {"exists": True}, Records.read(existing[:1], list(values)), "already existed: nothing created"
        if "xml_id" in key:
            raise StepError("a record created here cannot be given an XML id: key it by a field instead")
        record = self.records.model(model_name).create({**key, **values})
        return {"exists": False}, Records.read(record, list({**key, **values})), f"{record.display_name} created"

    def update_record(self, payload: dict) -> tuple[dict, dict, str]:
        model_name = payload.get("model", "")
        record = self.records.one(model_name, payload.get("key", {}))
        values = self.records.values(model_name, payload.get("values", {}))
        before = Records.read(record, list(values))
        record.write(values)
        return before, Records.read(record, list(values)), f"{record.display_name} updated"

    def archive_records(self, payload: dict) -> tuple[dict, dict, str]:
        model_name = payload.get("model", "")
        records = self.records.model(model_name)
        for key in payload.get("keys", []):
            records |= self.records.one(model_name, key)
        if "active" not in records._fields:
            raise StepError(f"{model_name} records cannot be archived")
        before = {"active": records.mapped("active")}
        records.write({"active": False})
        return before, {"active": records.mapped("active")}, f"{len(records)} archived"

    def merge_records(self, payload: dict) -> tuple[dict, dict, str]:
        raise StepError("merging records is not carried out automatically: propose it as a manual step")


class ChangeSetScript:
    @staticmethod
    def main(env) -> None:
        request = json.loads(REQUEST_FILE.read_text())
        result = StepRunner(env, request).run()
        RESULT_FILE.write_text(json.dumps(result, ensure_ascii=False, default=str))


ChangeSetScript.main(env)  # noqa: F821
