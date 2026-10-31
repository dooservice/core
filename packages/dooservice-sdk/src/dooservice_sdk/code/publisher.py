"""Pushing a development environment's commits and opening or updating their pull requests.

gitd does both, with the account's token, from its pool and never from the copy a console
wrote: it pushes the session's branch, opens a pull request for each submodule that changed
into the branch `.gitmodules` names for it, then the project's into the branch the
environment follows, and links them saying which to merge first. Publishing again in the
same session moves the same branch forward and updates the same pull requests, which is
also how a pull request GitHub failed to open is retried. Nothing reaches an environment
until somebody merges.
"""

from __future__ import annotations

from dooservice_git.checkout import Git
from dooservice_git.errors import GitdFailure
from dooservice_git.gitd.answers import GitFailure, OpenedPullRequest, PublishResponse
from dooservice_git.gitd.requests import PullRequestOptions
from dooservice_git.repo import Repo

from dooservice_models import Environment, EnvironmentMode, Project

from ..errors import PublishFailedError, PublishNeedsTokenError, PublishNotAllowedError
from .constants import SESSION_BRANCH, SESSION_ID_LENGTH
from .models import PublishedPull, PublishInput, PublishResult
from .pull_rules import PullRules
from .texts import PullTexts


class CodePublisher:
    def __init__(self, git: Git) -> None:
        self.git = git

    async def publish(
        self, project: Project, environment: Environment, token: str, request: PublishInput
    ) -> PublishResult:
        """Publish, and say what came of each pull request; the rules are checked before anything is pushed."""
        if environment.mode != EnvironmentMode.DEVELOPMENT or not project.repo_full_name:
            raise PublishNotAllowedError(environment.name)
        if not token:
            raise PublishNeedsTokenError()
        PullRules(request.language).check(request.title, request.body)
        body = PullTexts(request.language, environment.name).body(request.body, request.requested_by, request.tests)
        options = PullRequestOptions(
            open=True,
            title=request.title.strip(),
            body=body,
            base=environment.branch or "",
            draft=request.draft,
            submodules=True,
        )
        try:
            published = await self.git.publish(
                project.name, environment.name, self.branch(environment, request), token, options
            )
        except GitdFailure as failure:
            raise PublishFailedError(str(failure)) from failure
        return PublishedPulls(project.repo_full_name).of(published)

    @staticmethod
    def branch(environment: Environment, request: PublishInput) -> str:
        session = "".join(character for character in request.session.lower() if character.isalnum())
        return SESSION_BRANCH.format(environment=environment.name, session=session[:SESSION_ID_LENGTH])


class PublishedPulls:
    """gitd's answer as the console reads it: submodules first, the project's last."""

    def __init__(self, project_repository: str) -> None:
        self.project_repository = project_repository

    def of(self, published: PublishResponse) -> PublishResult:
        pulls = [
            self.pull(self.repository_of(submodule.url) or submodule.path, submodule.pull_request, submodule.failure)
            for submodule in published.submodule_pull_requests
        ]
        pulls.append(self.pull(self.project_repository, published.pull_request, published.pull_request_failure))
        return PublishResult(branch=published.branch, pull_requests=pulls)

    @staticmethod
    def repository_of(url: str) -> str:
        repository = Repo.of(url)
        return repository.path if repository is not None else url

    @staticmethod
    def pull(repository: str, opened: OpenedPullRequest | None, failure: GitFailure | None) -> PublishedPull:
        if opened is None:
            reason = (failure.git_said or failure.reason) if failure is not None else "no pull request was opened"
            return PublishedPull(repository=repository, failure=reason)
        return PublishedPull(repository=repository, url=opened.url, number=opened.number, updated=opened.updated)
