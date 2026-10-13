"""What a job says when gitd could not bring the project's repository up."""

from pathlib import Path
from typing import cast

from dooservice_git.checkout.layout import Layout
from dooservice_git.checkout.through_gitd.credentials import GitdCredentials
from dooservice_git.checkout.through_gitd.fetch import GitdFetch
from dooservice_git.checkout.through_gitd.workspaces import GitdWorkspaces
from dooservice_git.errors import GitdFailure, RepositoryNotReadError


def fetch() -> GitdFetch:
    return GitdFetch(Layout(Path("/var/lib/dooservice")), cast("GitdCredentials", None), cast("GitdWorkspaces", None))


def test_a_refused_read_names_the_repository_and_the_key() -> None:
    refused = GitdFailure("REASON_AUTH_REFUSED", "remote: Repository not found.", "https://github.com/acme/odoo")
    error = fetch().not_read("acme", "https://github.com/acme/odoo", refused)
    assert isinstance(error, RepositoryNotReadError)
    assert "deploy_key" in str(error)


def test_a_failure_that_is_not_about_access_says_what_git_said_and_blames_no_key() -> None:
    failed = GitdFailure("REASON_GIT_FAILED", "\tacme/payroll", "https://github.com/acme/odoo")
    error = fetch().not_read("acme", "https://github.com/acme/odoo", failed)
    assert error is failed
    assert "key" not in str(error)
