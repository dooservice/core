"""The calls this server makes to gitd about its workspaces, with what they all share.

A copy gitd did not make — every clone that predates it — is refused the first time it is
touched, and adopted then: linked to its pool and repacked, without the network. The call
is made again, and from then on the copy is gitd's like any other.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TypeVar

from ...errors import GitdFailure
from ...gitd import GitdClient
from ...gitd.answers import AdoptResult, DescribeResponse, PublishResponse, SyncSubmodulesResult, WorkspaceResult
from ...gitd.requests import (
    CheckoutRequest,
    Credential,
    Message,
    PathRequest,
    PrepareRequest,
    PublishRequest,
    PullRequestOptions,
    Revision,
    SyncSubmodulesRequest,
    UpdateRequest,
)

Answer = TypeVar("Answer")


class GitdWorkspaces:
    def __init__(self, client: GitdClient) -> None:
        self.client = client

    async def prepare(
        self,
        url: str,
        path: Path,
        branch: str,
        submodules: bool,
        credentials: list[Credential],
        full_history: bool = False,
        new_branch: str = "",
    ) -> WorkspaceResult:
        """`full_history` for a project's own repository, which a console reads `git log` in;
        everything else gets what it checks out, as it always did here."""
        request = PrepareRequest(
            url=url,
            path=str(path),
            revision=Revision(branch=branch) if branch else None,
            with_submodules=submodules,
            credentials=credentials,
            full_history=full_history,
            new_branch=new_branch,
        )
        return await self.streamed(path, "Prepare", request, WorkspaceResult)

    async def update(self, path: Path, branch: str, submodules: bool, credentials: list[Credential]) -> WorkspaceResult:
        request = UpdateRequest(path=str(path), branch=branch, with_submodules=submodules, credentials=credentials)
        return await self.streamed(path, "Update", request, WorkspaceResult)

    async def checkout(self, path: Path, commit: str, credentials: list[Credential]) -> WorkspaceResult:
        request = CheckoutRequest(path=str(path), commit=commit, with_submodules=True, credentials=credentials)
        return await self.streamed(path, "Checkout", request, WorkspaceResult)

    async def submodules(self, path: Path, only_url: str, credentials: list[Credential]) -> SyncSubmodulesResult:
        request = SyncSubmodulesRequest(path=str(path), only_url=only_url, credentials=credentials)
        return await self.streamed(path, "SyncSubmodules", request, SyncSubmodulesResult)

    async def streamed(self, path: Path, procedure: str, request: Message, result: type[Answer]) -> Answer:
        return await self.adopting(path, lambda: self.client.stream(f"WorkspaceService/{procedure}", request, result))

    async def describe(self, path: Path) -> DescribeResponse:
        return await self.client.call("WorkspaceService/Describe", PathRequest(path=str(path)), DescribeResponse)

    async def publish(
        self, path: Path, branch: str, credentials: list[Credential], pull_request: PullRequestOptions
    ) -> PublishResponse:
        request = PublishRequest(
            path=str(path), branch=branch, credentials=credentials, pull_request=pull_request, update=True
        )
        return await self.client.call("WorkspaceService/Publish", request, PublishResponse)

    async def remove(self, path: Path) -> None:
        await self.client.call("WorkspaceService/Remove", PathRequest(path=str(path)), dict)

    async def adopting(self, path: Path, call: Callable[[], Awaitable[Answer]]) -> Answer:
        try:
            return await call()
        except GitdFailure as failure:
            if failure.reason != "REASON_PATH_REFUSED" or not (path / ".git").is_dir():
                raise
        await self.client.stream("WorkspaceService/Adopt", PathRequest(path=str(path)), AdoptResult)
        return await call()
