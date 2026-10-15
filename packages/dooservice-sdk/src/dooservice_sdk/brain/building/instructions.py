"""What the AI may build for each kind of request, told in the words its rules are written in."""

from __future__ import annotations

from dooservice_protocol import BrainRequestKind

from .constants import BUILD_COMMON_RULES, BUILD_RULES


class BuildInstructions:
    def __init__(self, kind: str) -> None:
        self.kind = BrainRequestKind(kind)

    def text(self, values: dict[str, str]) -> str:
        rules = BUILD_COMMON_RULES + BUILD_RULES[self.kind]
        for name, value in values.items():
            rules = rules.replace(name, value)
        return rules
