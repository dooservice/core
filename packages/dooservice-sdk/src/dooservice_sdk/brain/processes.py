"""The business processes of a project, in words, each step standing on its facts.

The AI drafts them and a consultant reviews them. A reviewed process whose facts change
is not rewritten under the consultant's feet: it is marked to review, and the AI's new
text waits beside it as a proposal until somebody takes it.
"""

from __future__ import annotations

from datetime import UTC, datetime

from dooservice_protocol import ProcessState

from .constants import PROCESS_CONTENT_KEYS
from .errors import UnknownProcessError
from .store import BrainStore


class BrainProcesses:
    def __init__(self, store: BrainStore) -> None:
        self.store = store
        self.document = store.read(store.processes, {"processes": []})

    @property
    def all(self) -> list[dict]:
        return self.document.setdefault("processes", [])

    def find(self, key: str) -> dict:
        for process in self.all:
            if process.get("key") == key:
                return process
        raise UnknownProcessError(key)

    def save(self) -> None:
        self.store.write(self.store.processes, self.document)

    @staticmethod
    def facts_of(process: dict) -> set[str]:
        return {fact for step in process.get("steps", []) for fact in step.get("facts", [])}

    def mark_changed(self, touched: set[str]) -> int:
        marked = 0
        for process in self.all:
            hit = sorted(self.facts_of(process) & touched)
            if not hit:
                continue
            process["needs_draft"] = True
            process["changed_facts"] = sorted(set(process.get("changed_facts", [])) | set(hit))
            if process.get("state") == ProcessState.REVIEWED:
                process["state"] = ProcessState.STALE
            marked += 1
        return marked

    def language(self) -> str:
        """The language the processes are written in, English before there are any."""
        return next((str(process["language"]) for process in self.all if process.get("language")), "en")

    def pending(self, only_changed: bool) -> list[dict]:
        if not only_changed or not self.all:
            return list(self.all)
        return [process for process in self.all if process.get("needs_draft")]

    def apply_draft(self, drafted: list[dict], language: str) -> int:
        now = datetime.now(UTC).isoformat(timespec="seconds")
        for content in drafted:
            try:
                process = self.find(content["key"])
            except UnknownProcessError:
                self.all.append({**content, "state": ProcessState.DRAFT, "drafted_at": now, "language": language})
                continue
            if process.get("state") == ProcessState.DRAFT:
                process.update({key: content[key] for key in PROCESS_CONTENT_KEYS})
            else:
                process["proposal"] = {key: content[key] for key in PROCESS_CONTENT_KEYS}
            process.update(drafted_at=now, language=language, needs_draft=False)
        return len(drafted)

    def forget_drafts_except(self, keys: set[str]) -> int:
        """Drafts a full redraft no longer proposes go; what a consultant reviewed always stays."""
        kept = [p for p in self.all if p.get("state") != ProcessState.DRAFT or p.get("key") in keys]
        forgotten = len(self.all) - len(kept)
        self.document["processes"] = kept
        return forgotten

    def review(self, key: str, reviewer: str, name: str = "", steps: list[dict] | None = None) -> dict:
        process = self.find(key)
        proposal = process.pop("proposal", None)
        if steps is not None:
            process["steps"] = steps
        elif proposal:
            process.update(proposal)
        if name:
            process["name"] = name
        process.update(
            state=ProcessState.REVIEWED,
            reviewed_by=reviewer,
            changed_facts=[],
            needs_draft=False,
            reviewed_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        return process
