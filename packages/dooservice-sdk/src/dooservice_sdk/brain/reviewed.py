"""The processes a customer may be told about: the reviewed ones, in business words only.

A draft, or a reviewed process whose facts changed since, has not been checked as it
stands, so it is not shown. The ids of facts stay behind: they are technical names.
"""

from __future__ import annotations

from dooservice_protocol import ProcessState

from .processes import BrainProcesses
from .store import BrainStore


class ReviewedProcesses:
    def __init__(self, store: BrainStore) -> None:
        self.processes = BrainProcesses(store)

    def all(self) -> list[dict]:
        return [process for process in self.processes.all if process.get("state") == ProcessState.REVIEWED]

    def language(self) -> str:
        return self.processes.language()

    def about_first(self, screen_model: str) -> list[dict]:
        """Every reviewed process, the ones standing on the model of this screen first."""
        reviewed = self.all()
        if not screen_model:
            return reviewed
        model, fields = f"model:{screen_model}", f"field:{screen_model}."
        touching = [
            process
            for process in reviewed
            if any(fact == model or fact.startswith(fields) for fact in BrainProcesses.facts_of(process))
        ]
        return touching + [process for process in reviewed if process not in touching]

    @staticmethod
    def shown(process: dict) -> dict:
        steps = [{"title": step.get("title", ""), "text": step.get("text", "")} for step in process.get("steps", [])]
        return {
            "key": process.get("key", ""),
            "name": process.get("name", ""),
            "areas": process.get("areas", []),
            "summary": process.get("summary", ""),
            "steps": steps,
        }
