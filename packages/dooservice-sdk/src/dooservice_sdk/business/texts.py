"""What the agents are shown, as text: the reading, a form, and the form's outline.

The reading is counts and configuration names; a form is what people wrote. Nothing here
reads a record, so nothing here can leak one.
"""

from __future__ import annotations

import msgspec

from dooservice_protocol import Area, ConfigKind, ConfigOrigin, DocumentKind, ProcessFormData, ReadingResult


class FactsText:
    @staticmethod
    def lines(facts: ReadingResult) -> list[str]:
        lines = [f"Production read at {facts.read_at}, Odoo {facts.odoo_version}. Per area, usage and configuration:"]
        for area in facts.areas:
            usage = ", ".join(f"{bullet.count} {bullet.label}" for bullet in area.usage)
            lines.append(f"- {area.area} ({area.records} records): {usage or 'no counted records'}")
            for item in area.config:
                value = f" = {item.value}" if item.value else ""
                lines.append(f"  - {item.kind} «{item.name}»{value} · {item.origin} · {item.count} records point at it")
        if facts.outside:
            lines.append("Made outside a module:")
            lines += [f"- {item.kind} «{item.name}» on {item.value or '-'} · {item.origin}" for item in facts.outside]
        if facts.models:
            lines.append("Models with records: " + ", ".join(f"{model} {rows}" for model, rows in facts.models.items()))
        return lines


class FormText:
    @staticmethod
    def json(form: ProcessFormData) -> str:
        return msgspec.json.encode(form).decode()

    @staticmethod
    def outline() -> str:
        """The form's sections and keys, as the simulator's `Lo que lee la IA` shows them."""
        lines = []
        for field in msgspec.structs.fields(ProcessFormData):
            inner = field.type.__args__[0] if hasattr(field.type, "__args__") else field.type
            keys = ", ".join(item.name for item in msgspec.structs.fields(inner))
            suffix = "[]" if hasattr(field.type, "__args__") else ""
            lines.append(f"{field.name}{suffix} {{ {keys} }}")
        return "\n".join(lines)

    @staticmethod
    def closed_sets() -> str:
        return (
            f"areas: {', '.join(Area)}. document kinds: {', '.join(DocumentKind)}. "
            f"configuration kinds: {', '.join(ConfigKind)}. origins: {', '.join(ConfigOrigin)}."
        )
