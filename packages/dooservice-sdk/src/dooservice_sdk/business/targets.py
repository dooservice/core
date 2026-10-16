"""Kinds to Odoo models, names to keys, and references to bridge lookups.

A step names what it touches by kind and name; the bridge wants a model and a key. A value
written as `{"kind": "payment_term", "name": "30 days"}` becomes a lookup the bridge
resolves by name on the database it is bound to, so the same step fits the copy and
production whatever ids they hold.
"""

from __future__ import annotations

from dooservice_protocol import ConfigKind, DocumentKind

from .constants import DOCUMENT_MODELS, KIND_MODELS, SCOPE_FIELDS
from .errors import UnknownKindError


class TargetModels:
    @staticmethod
    def model_of(kind: str) -> str:
        if kind in ConfigKind.__members__.values():
            return KIND_MODELS[ConfigKind(kind)]
        if kind in DocumentKind.__members__.values():
            return DOCUMENT_MODELS[DocumentKind(kind)]
        raise UnknownKindError(kind)

    @staticmethod
    def key_of(name: str) -> dict[str, str]:
        return {"name": name}

    @classmethod
    def scope_field(cls, document: str, scope_kind: str) -> str:
        field = SCOPE_FIELDS.get((DocumentKind(document), ConfigKind(scope_kind)), "")
        if not field:
            raise UnknownKindError(f"{document} by {scope_kind}")
        return field

    @classmethod
    def lookup(cls, value: object) -> object:
        """A `{"kind", "name"}` reference as the bridge's own lookup; anything else as it is."""
        if isinstance(value, dict) and "kind" in value and "name" in value:
            model = cls.model_of(str(value["kind"]))
            return {"lookup": {"model": model, "key": cls.key_of(str(value["name"]))}}
        return value

    @classmethod
    def values(cls, values: dict) -> dict:
        return {field: cls.lookup(value) for field, value in values.items()}
