from __future__ import annotations

from pathlib import Path

import pygit2

from dooservice_sdk.git import GitService


class FakeSubmodule:
    def __init__(self, name: str, url: str, raises: Exception | None = None) -> None:
        self.name = name
        self.url = url
        self.raises = raises
        self.updated = False
        self.depth = None

    def update(self, init: bool, callbacks, depth: int = 0) -> None:
        if self.raises:
            raise self.raises
        self.updated = True
        self.depth = depth


class FakeRepo:
    def __init__(self, submodules: list[FakeSubmodule]) -> None:
        self.submodules = submodules

    def updated_names(self) -> list[str]:
        return [submodule.name for submodule in self.submodules if submodule.updated]


def register_key(service: GitService, project_name: str, repo_url: str) -> None:
    key_dir = service.submodule_key_dir(project_name, repo_url)
    key_dir.mkdir(parents=True, exist_ok=True)
    (key_dir / "url.txt").write_text(repo_url)
    (key_dir / "id_ed25519").write_text("private")


async def test_a_refused_submodule_does_not_take_the_others_with_it(tmp_path: Path) -> None:
    service = GitService(tmp_path)
    register_key(service, "acme", "git@github.com:org/mine.git")
    register_key(service, "acme", "git@github.com:vendor/theirs.git")
    repo = FakeRepo(
        [
            FakeSubmodule("mine", "git@github.com:org/mine.git"),
            FakeSubmodule("theirs", "git@github.com:vendor/theirs.git", raises=pygit2.GitError("auth required")),
        ]
    )

    pending = await service.update_submodules(repo, "acme")

    assert pending == ["git@github.com:vendor/theirs.git"]
    assert repo.updated_names() == ["mine"]


async def test_every_submodule_is_reported_when_none_can_be_fetched(tmp_path: Path) -> None:
    service = GitService(tmp_path)
    refused = FakeSubmodule("theirs", "git@github.com:vendor/theirs.git", raises=pygit2.GitError("auth"))
    repo = FakeRepo([refused])

    pending = await service.update_submodules(repo, "acme")

    assert pending == ["git@github.com:vendor/theirs.git"]
    assert repo.updated_names() == []


async def test_a_repository_without_submodules_has_nothing_pending(tmp_path: Path) -> None:
    service = GitService(tmp_path)

    assert await service.update_submodules(FakeRepo([]), "acme") == []


async def test_a_key_is_found_by_the_url_it_was_created_for(tmp_path: Path) -> None:
    service = GitService(tmp_path)
    url = "git@github.com:org/lib.git"
    register_key(service, "acme", url)

    assert service.load_submodule_keys("acme")[url].exists()


async def test_a_submodule_is_fetched_with_its_full_history(tmp_path: Path) -> None:
    service = GitService(tmp_path)
    url = "git@github.com:org/mine.git"
    register_key(service, "acme", url)
    repo = FakeRepo([FakeSubmodule("mine", url)])

    await service.update_submodules(repo, "acme")

    assert repo.submodules[0].depth == 0


async def test_a_submodule_failing_in_any_way_costs_only_itself(tmp_path: Path) -> None:
    service = GitService(tmp_path)
    register_key(service, "acme", "git@github.com:org/mine.git")
    repo = FakeRepo(
        [
            FakeSubmodule("pinned", "git@github.com:org/pinned.git", raises=KeyError("object not found")),
            FakeSubmodule("mine", "git@github.com:org/mine.git"),
        ]
    )

    pending = await service.update_submodules(repo, "acme")

    assert pending == ["git@github.com:org/pinned.git"]
    assert repo.updated_names() == ["mine"]
