"""Whether a repository can be read from this server, asked through gitd.

The answer has the shape the local `probe` gives, and the same words for why not, so the
orchestrator and the screen read it the same way whichever one asked.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from ...gitd import GitdClient
from ...gitd.answers import ProbeResponse
from ...gitd.requests import ProbeRequest
from ..probe import NOT_PUBLIC, UNREADABLE_ADDRESS, RepoAccess, RepoProbe
from .credentials import GitdCredentials


class GitdProbe:
    def __init__(self, client: GitdClient) -> None:
        self.client = client

    async def __call__(self, url: str, keys: Sequence[Path | None] = (), token: str = "") -> RepoProbe:
        credentials = GitdCredentials.of_one(url, [key for key in keys if key], token)
        answer = await self.client.call(
            "RepositoryService/Probe", ProbeRequest(url=url, credentials=credentials), ProbeResponse
        )
        if answer.access == "ACCESS_PUBLIC":
            return RepoProbe(url, RepoAccess.PUBLIC, branches=answer.branches, head=answer.default_branch)
        if answer.access == "ACCESS_REACHABLE":
            return RepoProbe(url, RepoAccess.REACHABLE, branches=answer.branches, head=answer.default_branch)
        return RepoProbe(url, RepoAccess.DENIED, detail(answer))


def detail(answer: ProbeResponse) -> str:
    """Why not, in the words the local probe uses for the same reasons."""
    failure = answer.failure
    reason = failure.reason if failure else ""
    if reason == "REASON_AUTH_REQUIRED":
        return NOT_PUBLIC
    if reason == "REASON_AUTH_REFUSED":
        return "the credential offered was refused"
    if reason == "REASON_BAD_ADDRESS":
        return UNREADABLE_ADDRESS
    if reason == "REASON_NOT_FOUND":
        return "not found with the credential offered"
    return failure.git_said if failure and failure.git_said else "the repository refused the connection"
