"""The short page an AI in a development console reads first about the project.

A few thousand tokens: what is installed, what the customer added, what runs on its own
and the processes as reviewed. The rest it asks for with the brain tools when it needs it.
"""

from __future__ import annotations

from .constants import INDEX_DEFINES_SHOWN, INDEX_FACTS_PER_KIND, INDEX_KINDS, INDEX_MEMORY_SHOWN
from .memory import BrainMemory
from .processes import BrainProcesses
from .store import BrainStore


class BrainIndex:
    def __init__(self, store: BrainStore) -> None:
        self.store = store

    def write(self) -> None:
        document = self.store.read(self.store.facts)
        facts: dict[str, dict] = document.get("facts", {})
        lines = [
            f"# Brain of this project — production read at {document.get('read_at', '?')}",
            f"Odoo {document.get('odoo_version', '?')}, commit {document.get('commit') or '?'}.",
            "Facts are ids like `module:sale`; ask the `brain_fact` tool for any of them.",
            "",
            "## Modules that are not Odoo's",
        ]
        for fact_id, fact in sorted(facts.items()):
            if fact.get("kind") == "module" and fact.get("origin") != "odoo":
                lines.append(f"- `{fact_id}` {fact.get('name')} ({fact.get('origin')}, {fact.get('path')})")
            elif fact.get("kind") == "code" and fact.get("defines"):
                lines.append(f"  - `{fact_id}` defines {', '.join(fact['defines'][:INDEX_DEFINES_SHOWN])}")
        for kind in INDEX_KINDS:
            chosen = [(key, fact) for key, fact in sorted(facts.items()) if fact.get("kind") == kind]
            if chosen:
                lines += ["", f"## {kind} ({len(chosen)})"]
                lines += [
                    f"- `{key}` {fact.get('name')} {fact.get('model', '')}"
                    for key, fact in chosen[:INDEX_FACTS_PER_KIND]
                ]
        lines += ["", "## Processes"]
        for process in BrainProcesses(self.store).all:
            lines.append(
                f"- `{process.get('key')}` {process.get('name')} [{process.get('state')}]: {process.get('summary', '')}"
            )
        lines += ["", "## Latest in the memory"]
        for entry in BrainMemory(self.store).entries()[:INDEX_MEMORY_SHOWN]:
            said = entry.get("text") or entry.get("label") or entry.get("commit", "")
            lines.append(f"- {entry.get('at')} {entry.get('kind')}: {said}")
        self.store.write_text(self.store.index, "\n".join(lines) + "\n")
