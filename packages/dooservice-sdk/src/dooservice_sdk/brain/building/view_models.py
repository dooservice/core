"""The models a module's views show, read from its XML with `defusedxml`."""

from __future__ import annotations

from pathlib import Path
from xml.etree.ElementTree import ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import parse

from ..constants import MAX_XML_BYTES, VIEW_MODEL


class ViewModels:
    def __init__(self, module_dir: Path) -> None:
        self.module_dir = module_dir

    def read(self) -> list[str]:
        models: set[str] = set()
        for source in sorted(self.module_dir.rglob("*.xml")):
            if source.stat().st_size > MAX_XML_BYTES:
                continue
            try:
                root = parse(source).getroot()
            except (ParseError, DefusedXmlException, OSError):
                continue
            for record in root.iter("record") if root is not None else ():
                if record.get("model") != VIEW_MODEL:
                    continue
                for field in record.iter("field"):
                    if field.get("name") == "model" and (field.text or "").strip():
                        models.add((field.text or "").strip())
        return sorted(models)
