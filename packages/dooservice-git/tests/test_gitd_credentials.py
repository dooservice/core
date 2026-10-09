"""One credential per repository, the one the orchestrator decided."""

from __future__ import annotations

from pathlib import Path

from dooservice_git import Repo
from dooservice_git.checkout import Keys, Layout, Reading
from dooservice_git.checkout.through_gitd.credentials import GitdCredentials

TOKEN = "secret"  # noqa: S105


def credentials_in(tmp_path: Path) -> GitdCredentials:
    layout = Layout(tmp_path)
    keys = Keys(layout)
    for url in ("git@github.com:contoso/odoo-pos.git", "git@github.com:client/custom.git"):
        repo = Repo.of(url)
        assert repo is not None
        directory = layout.key_dir("acme", repo)
        directory.mkdir(parents=True)
        (directory / "id_ed25519").write_text("private")
        (directory / "repo.txt").write_text(repo.https)
    project_key = layout.project_key_path("acme")
    project_key.parent.mkdir(parents=True)
    project_key.write_text("private")
    return GitdCredentials(layout, keys)


def test_each_repository_gets_its_key_the_token_or_the_project_key(tmp_path: Path) -> None:
    given = credentials_in(tmp_path).of_project(
        "acme", Reading(token=TOKEN, token_repos=["git@github.com:client/custom.git"])
    )
    by_prefix = {one.url_prefix: one for one in given}

    assert by_prefix["https://github.com/contoso/odoo-pos"].ssh_key_path.endswith("id_ed25519")
    assert by_prefix["https://github.com/client/custom"].https_token == TOKEN
    assert by_prefix["https://github.com/client/custom"].ssh_key_path == ""
    assert by_prefix[""].ssh_key_path.endswith("deploy_key/id_ed25519")
    assert len(given) == 3


def test_the_token_reaches_no_repository_it_was_not_named_for(tmp_path: Path) -> None:
    given = credentials_in(tmp_path).of_project("acme", Reading(token=TOKEN))

    assert all(one.https_token == "" for one in given)
