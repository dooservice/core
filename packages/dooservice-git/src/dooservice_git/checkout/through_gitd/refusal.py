"""What a job says when gitd could not read a repository.

A failure to read names the repository and the key it was read with. Any other failure
names the repository it was about and what git said, as gitd reported it: blaming the
key for a submodule git could not fetch sends whoever reads it to the wrong place.
"""

from __future__ import annotations

from ...errors import GitdFailure, GitError, RepositoryNotReadError
from ..layout import Layout

ACCESS_REASONS = frozenset({"REASON_AUTH_REQUIRED", "REASON_AUTH_REFUSED", "REASON_NOT_FOUND"})


class ReadRefusal:
    def __init__(self, layout: Layout) -> None:
        self.layout = layout

    def error(self, project_name: str, url: str, failure: GitdFailure) -> GitError:
        if failure.reason not in ACCESS_REASONS:
            return failure
        return RepositoryNotReadError(url, str(self.layout.project_key_path(project_name)), failure.said)
