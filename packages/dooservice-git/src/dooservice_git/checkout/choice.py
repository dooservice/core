"""Whether this server's git goes through gitd or is done here.

gitd is used when it answers, and what is done here is the rest: a server that has not
received it yet, or one where it is down, keeps working as it always did. The agent's
`git_backend` setting forces one or the other — `gitd` to fail loudly rather than fall
back, `local` to leave gitd out altogether.

Whether gitd answers is remembered for a minute: asking before every operation would put
a round trip in front of each one for an answer that does not change from one to the next.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
import time
from typing import ClassVar

from ..errors import GitdUnavailableError, GitError
from ..gitd import GitdClient
from ..gitd.answers import InfoResponse
from ..gitd.requests import InfoRequest
from .extra import ExtraAddons
from .fetch import Fetch
from .probe import RepoProbe
from .submodules import Submodules
from .through_gitd.extra import GitdExtraAddons
from .through_gitd.fetch import GitdFetch
from .through_gitd.submodules import GitdSubmodules


@dataclass(frozen=True, slots=True)
class GitBackend:
    """The four things a handler does with git, from whichever side does them. Both sides
    answer the same calls with the same results."""

    fetch:      Fetch | GitdFetch
    submodules: Submodules | GitdSubmodules
    extra:      ExtraAddons | GitdExtraAddons
    probe:      Callable[..., Awaitable[RepoProbe]]


class Choice:
    answered: ClassVar[dict[str, tuple[float, bool]]] = {}
    remembered_for: ClassVar[float] = 60.0

    def __init__(self, client: GitdClient, mode: str = "auto") -> None:
        self.client = client
        self.mode = mode

    async def gitd(self) -> bool:
        if self.mode == "local":
            return False
        key = str(self.client.socket)
        asked_at, answers = self.answered.get(key, (0.0, False))
        if time.monotonic() - asked_at > self.remembered_for:
            answers = await self.answers()
            self.answered[key] = (time.monotonic(), answers)
        if self.mode == "gitd" and not answers:
            raise GitdUnavailableError(key, "the agent is set to use gitd and nothing else")
        return answers

    async def answers(self) -> bool:
        try:
            await self.client.call("ServerService/Info", InfoRequest(), InfoResponse, timeout=3)
        except GitError:
            return False
        return True
