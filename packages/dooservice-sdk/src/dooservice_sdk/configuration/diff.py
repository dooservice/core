"""Two photographs of the same environment, turned into the operations that repeat it.

This is where a session of clicking in Odoo becomes something that can be read, reviewed
and run somewhere else. The rules are few and blunt on purpose:

A record that is in the second photograph and not in the first is created. One that is in
both with different values is updated, and only the fields that changed travel. One that
was archived is archived, if the catalogue says that model can be. Anything else — a
record that was deleted, one that no key names, a value that points at something the
catalogue does not capture — is not repeated: it leaves as a step for a person, with the
reason next to it. Modules always go first, because the rest of the plan may depend on
tables that do not exist yet.
"""

from __future__ import annotations

import msgspec

from .catalog import ConfigCatalog, Risk
from .keys import KeyMaker, Portable
from .snapshot import ConfigSnapshot, SnapshotView

INSTALL_MODULES = "install_modules"
CREATE = "create"
UPDATE = "update"
ARCHIVE = "archive"
MODULE_ORDER = 0


class ConfigOperation(msgspec.Struct):
    operation: str
    model: str
    key: dict = msgspec.field(default_factory=dict)
    values: dict = msgspec.field(default_factory=dict)
    previous: dict = msgspec.field(default_factory=dict)
    order: int = 0
    risk: Risk = Risk.MEDIUM
    label: str = ""


class ManualStep(msgspec.Struct):
    model: str
    reason: str
    key: dict = msgspec.field(default_factory=dict)
    values: dict = msgspec.field(default_factory=dict)
    label: str = ""


class ConfigDiff(msgspec.Struct):
    operations: list[ConfigOperation] = msgspec.field(default_factory=list)
    manual: list[ManualStep] = msgspec.field(default_factory=list)
    modules: list[str] = msgspec.field(default_factory=list)
    risk: Risk = Risk.LOW

    @property
    def empty(self) -> bool:
        return not self.operations and not self.manual


class DiffBuilder:
    def __init__(self, catalog: ConfigCatalog) -> None:
        self.catalog = catalog
        self.keys = KeyMaker(catalog)
        self.portable = Portable(catalog)

    def between(self, before: ConfigSnapshot, after: ConfigSnapshot) -> ConfigDiff:
        start, end = SnapshotView(before), SnapshotView(after)
        diff = ConfigDiff()
        self.modules(start, end, diff)
        for spec in self.catalog.models:
            self.model(spec.model, start, end, diff)
        diff.risk = self.catalog.worst([operation.risk for operation in diff.operations])
        return diff

    def modules(self, before: SnapshotView, after: SnapshotView, diff: ConfigDiff) -> None:
        added = [name for name in after.modules if name not in set(before.modules)]
        removed = [name for name in before.modules if name not in set(after.modules)]
        if added:
            diff.modules = added
            diff.operations.append(
                ConfigOperation(
                    operation=INSTALL_MODULES,
                    model="ir.module.module",
                    values={"names": added},
                    order=MODULE_ORDER,
                    risk=Risk.MEDIUM,
                    label="Modules",
                )
            )
        for name in removed:
            diff.manual.append(
                ManualStep(
                    model="ir.module.module",
                    reason="uninstalling a module is never repeated automatically",
                    values={"name": name},
                    label="Modules",
                )
            )

    def model(self, model: str, before: SnapshotView, after: SnapshotView, diff: ConfigDiff) -> None:
        spec = self.catalog.of(model)
        if model not in after.models:
            return
        start, nameless_before = self.named(model, before, after)
        end, nameless_after = self.named(model, after, after)
        self.nameless(spec, nameless_before, nameless_after, diff)
        for signature, row in end.items():
            was = start.get(signature)
            if was is None:
                self.created(spec, row, after, diff)
            else:
                self.changed(spec, was, row, after, diff)
        for signature, row in start.items():
            if signature not in end:
                self.gone(spec, row, diff)

    def named(self, model: str, source: SnapshotView, reference: SnapshotView) -> tuple[dict, list]:
        """Every record of a model by the name it answers to, and how many have none.

        A nameless row cannot be matched with anything in the other photograph without
        guessing, and guessing is what this design exists to avoid — so it is left out of
        the comparison and counted, because a difference nobody mentions is worse than one
        that cannot be repeated.
        """
        held = source.models.get(model)
        if held is None:
            return {}, []
        named, nameless = {}, []
        for row in held.rows:
            outcome = self.keys.of(model, row, held.rows, held.relations, reference)
            if outcome.ok:
                named[self.signature(outcome.key)] = {"key": outcome.key, "row": row}
            else:
                nameless.append(row)
        return named, nameless

    @staticmethod
    def signature(key: dict) -> str:
        return repr(sorted((field, repr(value)) for field, value in key.items()))

    def values(self, spec, row: dict, reference: SnapshotView, fields, skip_empty: bool = False) -> tuple[dict, list]:
        """The fields as they will travel, and the ones that cannot.

        On a creation the fields that hold nothing are left out rather than written as
        null: a field can be empty here because this Odoo computes it elsewhere — account
        codes moved in 19 — and setting it to null on the other side would be a change
        nobody asked for.
        """
        held = reference.models[spec.model]
        carried, refused = {}, []
        for field in fields:
            value = row.get(field)
            if skip_empty and value is None:
                continue
            outcome = self.portable.of(value, held.relations.get(field, ""), reference)
            if outcome.ok:
                carried[field] = outcome.value
            else:
                refused.append(f"{field}: {outcome.reason}")
        return carried, refused

    def created(self, spec, named: dict, reference: SnapshotView, diff: ConfigDiff) -> None:
        if not named["row"].get("active", True):
            return
        carried, refused = self.values(spec, named["row"], reference, spec.fields, skip_empty=True)
        if refused:
            diff.manual.append(
                ManualStep(
                    model=spec.model,
                    reason=f"it could not be described without ids — {refused[0]}",
                    key=named["key"],
                    values=carried,
                    label=spec.label,
                )
            )
            return
        diff.operations.append(
            ConfigOperation(
                operation=CREATE,
                model=spec.model,
                key=named["key"],
                values=carried,
                order=spec.order,
                risk=spec.risk,
                label=spec.label,
            )
        )

    def changed(self, spec, was: dict, now: dict, reference: SnapshotView, diff: ConfigDiff) -> None:
        if was["row"].get("active", True) and not now["row"].get("active", True):
            self.archived(spec, now, diff)
            return
        differing = [field for field in spec.fields if was["row"].get(field) != now["row"].get(field)]
        if not differing:
            return
        carried, refused = self.values(spec, now["row"], reference, differing)
        previous, _ = self.values(spec, was["row"], reference, differing)
        if refused:
            diff.manual.append(
                ManualStep(
                    model=spec.model,
                    reason=f"what changed could not be described without ids — {refused[0]}",
                    key=now["key"],
                    values=carried,
                    label=spec.label,
                )
            )
            return
        diff.operations.append(
            ConfigOperation(
                operation=UPDATE,
                model=spec.model,
                key=now["key"],
                values=carried,
                previous=previous,
                order=spec.order,
                risk=spec.risk,
                label=spec.label,
            )
        )

    def archived(self, spec, named: dict, diff: ConfigDiff) -> None:
        if not spec.archivable:
            diff.manual.append(
                ManualStep(
                    model=spec.model,
                    reason="this record was archived, and archiving it elsewhere is a decision for a person",
                    key=named["key"],
                    label=spec.label,
                )
            )
            return
        diff.operations.append(
            ConfigOperation(
                operation=ARCHIVE,
                model=spec.model,
                key=named["key"],
                order=spec.order,
                risk=Risk.HIGH,
                label=spec.label,
            )
        )

    def nameless(self, spec, before: list, after: list, diff: ConfigDiff) -> None:
        """Say something about the records no key names, but only when they moved.

        A model can hold a handful of rows nobody can name — a sequence without a code,
        say — and saying so on every diff of an environment nobody touched is noise that
        teaches people to skip the notes. So they are compared as they are: same rows,
        nothing to report; different rows, a step for a person.
        """
        if self.shapes(before) == self.shapes(after):
            return
        diff.manual.append(
            ManualStep(
                model=spec.model,
                reason=(
                    f"{max(len(after), len(before))} records of this model have no name that tells them apart, "
                    "and something among them changed"
                ),
                label=spec.label,
            )
        )

    @staticmethod
    def shapes(rows: list) -> list[str]:
        without_ids = (sorted((field, repr(value)) for field, value in row.items() if field != "id") for row in rows)
        return sorted(repr(row) for row in without_ids)

    def gone(self, spec, named: dict, diff: ConfigDiff) -> None:
        diff.manual.append(
            ManualStep(
                model=spec.model,
                reason="this record is no longer there, and deleting one in production is never repeated automatically",
                key=named["key"],
                label=spec.label,
            )
        )
