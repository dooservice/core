"""What the agent asks gitd, as the contract in `gitd/v1/gitd.proto` names it.

Written in Connect's JSON, which is the protobuf JSON mapping: field names in lower camel
case, and a field left at its default left out. Leaving it out is what keeps a credential
to the one secret it carries — the contract allows a token or a key, never both.
"""

from __future__ import annotations

import msgspec


class Message(msgspec.Struct, rename="camel", omit_defaults=True):
    """Any message of the contract."""


class Credential(Message):
    """What opens the repositories whose canonical address starts with `url_prefix`."""

    url_prefix: str = ""
    https_token: str = ""
    ssh_key_path: str = ""


class Revision(Message):
    branch: str = ""
    commit: str = ""


class PrepareRequest(Message):
    url: str
    path: str
    revision: Revision | None = None
    with_submodules: bool = False
    credentials: list[Credential] = msgspec.field(default_factory=list)
    full_history: bool = False
    new_branch: str = ""


class UpdateRequest(Message):
    path: str
    branch: str = ""
    with_submodules: bool = False
    credentials: list[Credential] = msgspec.field(default_factory=list)


class CheckoutRequest(Message):
    path: str
    commit: str
    with_submodules: bool = False
    credentials: list[Credential] = msgspec.field(default_factory=list)


class SyncSubmodulesRequest(Message):
    path: str
    only_url: str = ""
    credentials: list[Credential] = msgspec.field(default_factory=list)


class PathRequest(Message):
    """Describe, Remove and Adopt: they all ask about one path and nothing else."""

    path: str


class PullRequestOptions(Message):
    """The pull requests a publish opens, or updates when its branch already has them.

    `base` empty is the repository's default branch; with `submodules`, each changed
    submodule gets one too, into the branch `.gitmodules` names for it.
    """

    open: bool = False
    title: str = ""
    body: str = ""
    base: str = ""
    draft: bool | None = None
    submodules: bool = False


class PublishRequest(Message):
    """`update` lets the branch exist already: it moves only forward, and its pull requests
    are updated instead of opened again."""

    path: str
    branch: str
    credentials: list[Credential] = msgspec.field(default_factory=list)
    pull_request: PullRequestOptions | None = None
    update: bool = False


class DiffRequest(Message):
    """`max_bytes` cuts the diff short; gitd answers at most 8 MiB whatever is asked."""

    path: str
    files: list[str] = msgspec.field(default_factory=list)
    max_bytes: int = 0


class ProbeRequest(Message):
    url: str
    credentials: list[Credential] = msgspec.field(default_factory=list)


class InfoRequest(Message):
    pass


class RetireRequest(Message):
    unused_for_seconds: int = 0


class PublishSettings(Message):
    """The rules gitd checks commit by commit before it pushes a repository under `url_prefix`."""

    url_prefix: str = ""
    preset: str = ""
    protected_paths: list[str] = msgspec.field(default_factory=list)
    kept_paths: list[str] = msgspec.field(default_factory=list)
    max_changed_files: int | None = None
    branch_prefix: str = ""


class SetSettingsRequest(Message):
    settings: PublishSettings
