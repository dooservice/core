"""What gitd answers, as the contract names it.

An `int64` travels as a string in protobuf's JSON, so answers are read leniently: msgspec
turns `"62842934"` back into the number it is.

Annotations here are evaluated as written, not postponed: msgspec has to resolve `Event`'s
type parameter when a stream names the result it carries.
"""

import msgspec

from .requests import Message


class Progress(Message):
    phase: str = ""
    percent: int = 0
    repository: str = ""


class GitFailure(Message):
    reason: str = ""
    git_said: str = ""
    repository: str = ""


class PendingSubmodule(Message):
    url: str = ""
    path: str = ""
    failure: GitFailure | None = None


class SubmoduleState(Message):
    path: str = ""
    url: str = ""
    commit: str = ""
    checked_out: bool = False


class WorkspaceResult(Message):
    commit: str = ""
    branch: str = ""
    pending_submodules: list[PendingSubmodule] = msgspec.field(default_factory=list)


class SyncSubmodulesResult(Message):
    submodules: list[SubmoduleState] = msgspec.field(default_factory=list)
    pending_submodules: list[PendingSubmodule] = msgspec.field(default_factory=list)


class DescribeResponse(Message):
    url: str = ""
    commit: str = ""
    branch: str = ""
    modified: bool = False
    submodules: list[SubmoduleState] = msgspec.field(default_factory=list)


class AdoptResult(Message):
    bytes_released: int = 0


class PublishedRepository(Message):
    url: str = ""
    path: str = ""
    commit: str = ""
    subjects: list[str] = msgspec.field(default_factory=list)


class OpenedPullRequest(Message):
    url: str = ""
    number: int = 0
    updated: bool = False


class SubmodulePullRequest(Message):
    """A changed submodule's pull request, or why it could not be opened."""

    path: str = ""
    url: str = ""
    pull_request: OpenedPullRequest | None = None
    failure: GitFailure | None = None


class PublishResponse(Message):
    branch: str = ""
    repository: PublishedRepository | None = None
    submodules: list[PublishedRepository] = msgspec.field(default_factory=list)
    pull_request: OpenedPullRequest | None = None
    pull_request_failure: GitFailure | None = None
    submodule_pull_requests: list[SubmodulePullRequest] = msgspec.field(default_factory=list)


class DiffResponse(Message):
    base: str = ""
    diff: str = ""
    truncated: bool = False


class ProbeResponse(Message):
    access: str = ""
    branches: list[str] = msgspec.field(default_factory=list)
    default_branch: str = ""
    failure: GitFailure | None = None
    commits: dict[str, str] = msgspec.field(default_factory=dict)


class RetireResponse(Message):
    retired: int = 0
    freed_bytes: int = 0


class InfoResponse(Message):
    version: str = ""
    git_version: str = ""
    pools: int = 0
    pools_bytes: int = 0


class Event[Result](Message):
    """One message of a stream: progress while it works, then its result."""

    progress: Progress | None = None
    result: Result | None = None
