"""What a console asks to publish, and what came of it."""

from __future__ import annotations

import msgspec


class TestRun(msgspec.Struct):
    """One `dooservice test` of the session: its modules, whether they passed, when and how long."""

    modules: str
    passed: bool
    at: str = ""
    seconds: int = 0


class PublishInput(msgspec.Struct):
    """A publish as somebody asked it from a console: their pull request, and who they are."""

    title: str
    body: str
    session: str
    draft: bool = False
    tests: list[TestRun] = msgspec.field(default_factory=list)
    requested_by: str = ""
    language: str = ""


class PublishedPull(msgspec.Struct):
    """A pull request opened or updated, or the reason it was not."""

    repository: str
    url: str = ""
    number: int = 0
    updated: bool = False
    failure: str = ""


class PublishResult(msgspec.Struct):
    branch: str
    pull_requests: list[PublishedPull] = msgspec.field(default_factory=list)

    @property
    def failed(self) -> list[PublishedPull]:
        return [pull for pull in self.pull_requests if pull.failure]

    def lines(self) -> list[str]:
        """What the console prints: the branch, then one line per pull request."""
        lines = [f"Branch {self.branch}"]
        for pull in self.pull_requests:
            if pull.failure:
                lines.append(f"Failed  {pull.repository}: {pull.failure}")
            else:
                done = "Updated" if pull.updated else "Opened "
                lines.append(f"{done} {pull.repository}#{pull.number} {pull.url}")
        return lines
