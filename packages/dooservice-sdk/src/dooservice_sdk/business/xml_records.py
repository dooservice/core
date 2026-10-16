"""The views and reports a module's XML declares, counted and named, never rendered.

The customer's XML is parsed with `defusedxml`, which refuses entity tricks a file on
this server has no business using.
"""

from __future__ import annotations

from pathlib import Path
from xml.etree.ElementTree import Element, ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import parse

from .constants import MAX_XML_BYTES, REPORT_MODEL, VIEW_MODEL


class XmlRecords:
    def __init__(self, module_dir: Path) -> None:
        self.module_dir = module_dir
        self.views = 0
        self.reports = 0
        self.extends: set[str] = set()

    def read(self) -> dict:
        for source in sorted(self.module_dir.rglob("*.xml")):
            if "static" in source.relative_to(self.module_dir).parts or source.stat().st_size > MAX_XML_BYTES:
                continue
            try:
                root = parse(source).getroot()
            except (ParseError, DefusedXmlException, OSError):
                continue
            for element in root.iter() if root is not None else ():
                self.read_element(element)
        return {"views": self.views, "reports": self.reports, "extends_views": sorted(self.extends)}

    def read_element(self, element: Element) -> None:
        if element.tag == "report":
            self.reports += 1
            return
        model = element.get("model", "")
        if element.tag == "template" or (element.tag == "record" and model == VIEW_MODEL):
            self.views += 1
            parent = element.get("inherit_id") or self.inherit_ref(element)
            if parent:
                self.extends.add(parent)
        elif element.tag == "record" and model == REPORT_MODEL:
            self.reports += 1

    @staticmethod
    def inherit_ref(element: Element) -> str:
        for child in element:
            if child.tag == "field" and child.get("name") == "inherit_id":
                return child.get("ref", "")
        return ""
