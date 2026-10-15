"""What the AI is told to build: one module for one request, within what its kind allows.

The rules every console session follows are in the operator's AGENTS.md; this adds the
request, the module's name and where it goes, what its kind may do, and for an adoption
what was made by hand, read from the brain's facts.
"""

from __future__ import annotations

import json

from dooservice_protocol import BrainBuildArgs

from .instructions import BuildInstructions


class BuildPrompt:
    def __init__(
        self, args: BrainBuildArgs, module: str, directory: str, version: str, adopted: dict[str, dict] | None = None
    ) -> None:
        self.args = args
        self.module = module
        self.directory = directory
        self.version = version
        self.adopted = adopted or {}

    def text(self) -> str:
        values = {
            "{version}": self.version,
            "{module}": self.module,
            "{directory}": self.directory,
            "{language}": self.args.language or "en",
        }
        rules = BuildInstructions(self.args.kind).text(values)
        lines = [rules, "", f"Request #{self.args.number}: {self.args.title}", self.args.text]
        if self.args.summary:
            lines += ["", f"As it was read back to the person: {self.args.summary}"]
        if self.args.model:
            lines.append(f"It is mainly about the model {self.args.model}.")
        if self.adopted:
            lines += ["", "Made by hand, to adopt, one per line: id | what the brain knows of it"]
            lines += [f"{fact_id} | {json.dumps(fact, ensure_ascii=False)}" for fact_id, fact in self.adopted.items()]
        if self.args.review_comment:
            lines += ["", f"A consultant reviewed the last version and asked: {self.args.review_comment}"]
        return "\n".join(lines)
