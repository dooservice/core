"""Pushing a development environment's commits and opening their pull requests.

gitd pushes them to a branch nobody has yet, with the account's token, from its pool and
never from the copy a console wrote. Then a pull request is opened for each submodule that
changed and one for the project, into the branch the environment follows. Nothing reaches
an environment until somebody merges: production takes code from a merge, and from no
console.
"""

from __future__ import annotations

from datetime import UTC, datetime

from dooservice_git import Repo
from dooservice_git.checkout import Git
from dooservice_git.errors import GitdFailure

from dooservice_models import Environment, EnvironmentMode, Project

from ..errors import PublishFailedError, PublishNeedsTokenError, PublishNotAllowedError
from .pull_rules import PullRules
from .pulls import GitHubPulls
from .texts import PullTexts


class CodePublisher:
    def __init__(self, git: Git) -> None:
        self.git = git

    async def publish(
        self, project: Project, environment: Environment, token: str, title: str, body: str, language: str = ""
    ) -> dict:
        """Publish, and say where: the branch and every pull request opened for it.

        `title` and `body` are the ones somebody wrote — an AI agent, usually — and must
        follow the rules before anything is pushed; when they are empty, the commits are
        what they say, in `language`. Every description is signed as Dooservice's.
        """
        if environment.mode != EnvironmentMode.DEVELOPMENT or not project.repo_full_name:
            raise PublishNotAllowedError(environment.name)
        if not token:
            raise PublishNeedsTokenError()
        PullRules(language).check(title, body)
        branch = f"dooservice/{environment.name}-{datetime.now(UTC):%Y%m%d-%H%M%S}"
        try:
            published = await self.git.publish(project.name, environment.name, branch, token)
        except GitdFailure as failure:
            raise PublishFailedError(str(failure)) from failure

        pulls = GitHubPulls(token)
        texts = PullTexts(language, environment.name)
        opened = []
        for submodule in published.submodules:
            repository = Repo.of(submodule.url)
            if repository is None:
                continue
            base = await pulls.default_branch(repository.path)
            sub_title = title or texts.title(submodule.subjects)
            sub_body = texts.signed(texts.for_project(body or texts.body(submodule.subjects), project.repo_full_name))
            url = await pulls.open(repository.path, branch, base, sub_title, sub_body)
            opened.append({"repository": repository.path, "url": url})

        subjects = published.repository.subjects if published.repository else []
        main_title = title or texts.title(subjects)
        main_body = texts.signed(texts.with_submodules(body or texts.body(subjects), opened))
        base = environment.branch or await pulls.default_branch(project.repo_full_name)
        url = await pulls.open(project.repo_full_name, branch, base, main_title, main_body)
        return {"branch": branch, "pull_requests": [*opened, {"repository": project.repo_full_name, "url": url}]}
