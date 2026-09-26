"""What git on this disk refuses to do, and why.

Each one says what was tried and against what: the far end answers `remote rejected
authentication: Failed getting response` whether the key is wrong, missing or never
offered, and a message that repeats that is a message nobody can act on.
"""

from __future__ import annotations


class GitError(Exception):
    """Anything git could not do here."""


class CommitNotFoundError(GitError):
    def __init__(self, commit_sha: str) -> None:
        super().__init__(f"commit {commit_sha!r} not found in local repository")


class ProjectKeyMissingError(GitError):
    """This server does not have the key it reads the project's repository with.

    Without it there is no way to clone or fetch, and letting it try anyway gives an SSH
    error that says nothing: `remote rejected authentication: Failed getting response`,
    which is what the far end answers when it is offered a key that is not there.
    """

    def __init__(self, project_name: str, key_path: str) -> None:
        super().__init__(
            f"project {project_name!r} has no deploy key on this server ({key_path}): "
            "generate it from the project's screen and authorize it in the repository"
        )


class RepositoryNotReadError(GitError):
    """The project's repository could not be read with what this server holds.

    What the far end answers —`remote rejected authentication`, for one— names neither
    what was tried nor against what, and without that there is nothing to look at. This
    names both.
    """

    def __init__(self, repo_url: str, key_path: str, said: str) -> None:
        super().__init__(f"could not read {repo_url} with the key at {key_path}: {said}")


class TamperedWorkingCopyError(GitError):
    """The repository came back from a console in a shape git never leaves it in."""

    def __init__(self, path: str, reason: str) -> None:
        super().__init__(f"the working copy at {path} cannot be trusted: {reason}")


class UnreadableAddressError(GitError):
    """The address given names no repository this platform can fetch."""

    def __init__(self, url: str) -> None:
        super().__init__(f"{url!r} does not name a repository this platform can fetch")
