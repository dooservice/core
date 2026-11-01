"""How the failures of packages that know nothing of the panel's catalog are named."""

from __future__ import annotations

from dooservice_git.errors import (
    GitdFailure,
    GitdUnavailableError,
    GitError,
    ProjectKeyMissingError,
    RepositoryNotReadError,
    UnreadableAddressError,
)

from dooservice_docker.errors import ImagePullFailedError
from dooservice_models import EnvironmentNotFoundError, EnvironmentWithoutContainerError, ProjectNotFoundError
from dooservice_protocol import FailureCode

#: The code each foreign error is reported with, a subclass before the class it extends.
FOREIGN_FAILURES: tuple[tuple[type[BaseException], FailureCode], ...] = (
    (ProjectKeyMissingError, FailureCode.PROJECT_KEY_MISSING),
    (RepositoryNotReadError, FailureCode.REPOSITORY_NOT_READ),
    (UnreadableAddressError, FailureCode.UNREADABLE_ADDRESS),
    (GitdUnavailableError, FailureCode.GITD_UNAVAILABLE),
    (GitdFailure, FailureCode.GIT_FAILED),
    (GitError, FailureCode.GIT_FAILED),
    (EnvironmentWithoutContainerError, FailureCode.ENVIRONMENT_WITHOUT_CONTAINER),
    (EnvironmentNotFoundError, FailureCode.ENVIRONMENT_NOT_FOUND),
    (ProjectNotFoundError, FailureCode.PROJECT_NOT_FOUND),
    (ImagePullFailedError, FailureCode.IMAGE_PULL_FAILED),
)
#: What gitd's refusal of a repository is reported with; any other reason is `GIT_FAILED`.
GIT_REFUSALS: dict[str, FailureCode] = {
    "REASON_AUTH_REQUIRED": FailureCode.REPOSITORY_NEEDS_ACCESS,
    "REASON_AUTH_REFUSED": FailureCode.REPOSITORY_ACCESS_REFUSED,
    "REASON_NOT_FOUND": FailureCode.REPOSITORY_NOT_FOUND,
}
