"""A model's answer brought to the shape it was asked for before it is read.

Models drift on the small things: one item where a list was asked for, a list where one text
was, a number as text, a null for a field that has a default, a required text left out. Each
of those is brought to the shape by the struct's own type information; anything else is left
as it came and still fails when it is read, with the place it failed at.
"""

from __future__ import annotations

import msgspec
import msgspec.inspect as shapes

from .constants import JOINED_TEXT_SEPARATOR


class LenientShape:
    @classmethod
    def of(cls, value: object, shape: type) -> object:
        return cls.fitted(value, shapes.type_info(shape))

    @classmethod
    def fitted(cls, value: object, shape: shapes.Type) -> object:
        if isinstance(shape, shapes.StructType):
            return cls.struct(value, shape)
        if isinstance(shape, shapes.ListType | shapes.SetType | shapes.FrozenSetType):
            return cls.listed(value, shape.item_type)
        if isinstance(shape, shapes.StrType):
            return cls.text(value)
        if isinstance(shape, shapes.UnionType):
            return cls.optional(value, shape)
        return value

    @classmethod
    def optional(cls, value: object, shape: shapes.UnionType) -> object:
        kinds = [member for member in shape.types if not isinstance(member, shapes.NoneType)]
        return cls.fitted(value, kinds[0]) if len(kinds) == 1 else value

    @classmethod
    def struct(cls, value: object, shape: shapes.StructType) -> object:
        if not isinstance(value, dict):
            return value
        fitted = dict(value)
        for field in shape.fields:
            item = fitted.get(field.encode_name)
            if item is None:
                fitted.pop(field.encode_name, None)
                if field.required:
                    fitted[field.encode_name] = cls.empty(field.type)
                continue
            fitted[field.encode_name] = cls.fitted(item, field.type)
        return fitted

    @classmethod
    def listed(cls, value: object, item: shapes.Type) -> object:
        if value is None:
            return []
        items = value if isinstance(value, list) else [value]
        return [cls.fitted(entry, item) for entry in items if entry is not None]

    @staticmethod
    def text(value: object) -> object:
        if isinstance(value, bool):
            return value
        if isinstance(value, int | float):
            return str(value)
        if isinstance(value, list) and all(isinstance(entry, str | int | float) for entry in value):
            return JOINED_TEXT_SEPARATOR.join(str(entry) for entry in value)
        return value

    @staticmethod
    def empty(shape: shapes.Type) -> object:
        if isinstance(shape, shapes.StrType):
            return ""
        if isinstance(shape, shapes.IntType | shapes.FloatType):
            return 0
        if isinstance(shape, shapes.BoolType):
            return False
        if isinstance(shape, shapes.ListType):
            return []
        if isinstance(shape, shapes.UnionType) and any(isinstance(member, shapes.NoneType) for member in shape.types):
            return None
        raise msgspec.ValidationError(f"a required {type(shape).__name__} is missing")
