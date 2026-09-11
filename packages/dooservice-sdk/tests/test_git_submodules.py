from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import pygit2
import pytest

from dooservice_sdk.git import GitService
from dooservice_sdk.git.service import HARDENED_GIT


@pytest.fixture(autouse=True)
def allow_file_submodules(monkeypatch: pytest.MonkeyPatch) -> None:
    """git refuses `file://` submodules since CVE-2022-39253. Production clones over
    SSH; these fixtures are local, so the permission is granted to the test only."""
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "protocol.file.allow")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "always")
    monkeypatch.setattr(
        "dooservice_sdk.git.service.HARDENED_GIT",
        tuple(
            part for option in zip(HARDENED_GIT[::2], HARDENED_GIT[1::2], strict=True)
            if option[1] != "protocol.file.allow=never" for part in option
        ),
    )


def git(*args: str, cwd: Path) -> str:
    result = subprocess.run(
        ["git", "-c", "protocol.file.allow=always", *args],
        cwd=cwd, check=True, capture_output=True, text=True,
    )
    return result.stdout.strip()


def make_submodule_repo(root: Path) -> tuple[Path, str]:
    """A repository whose interesting commit sits on a branch that is not the default
    one — the shape `branch = v18.2` produces, and the shape a shallow clone misses."""
    path = root / "sub"
    path.mkdir()
    git("init", "-q", "-b", "main", ".", cwd=path)
    git("config", "user.email", "t@t", cwd=path)
    git("config", "user.name", "t", cwd=path)
    (path / "addon.py").write_text("default branch\n")
    git("add", "-A", cwd=path)
    git("commit", "-qm", "on main", cwd=path)

    git("checkout", "-qb", "v18.2", cwd=path)
    (path / "addon.py").write_text("pinned on v18.2\n")
    git("commit", "-qam", "on v18.2", cwd=path)
    pinned = git("rev-parse", "HEAD", cwd=path)

    # The default branch moves on, so the pinned commit is not any branch's tip.
    git("checkout", "-q", "main", cwd=path)
    (path / "addon.py").write_text("default branch moved on\n")
    git("commit", "-qam", "later on main", cwd=path)
    return path, pinned


def make_parent_repo(root: Path, sub: Path) -> Path:
    path = root / "parent"
    path.mkdir()
    git("init", "-q", "-b", "main", ".", cwd=path)
    git("config", "user.email", "t@t", cwd=path)
    git("config", "user.name", "t", cwd=path)
    git("submodule", "add", "-q", "-b", "v18.2", f"file://{sub}", "addons/mine", cwd=path)
    git("commit", "-qm", "add submodule", cwd=path)

    # `submodule add` clones as it goes. A freshly cloned parent — which is what an
    # environment actually starts from — has the gitlink and nothing on disk.
    shutil.rmtree(path / "addons" / "mine")
    shutil.rmtree(path / ".git" / "modules" / "addons" / "mine")
    return path


async def test_a_submodule_pinned_off_the_default_branch_is_checked_out(tmp_path: Path) -> None:
    """The failure that took environments down: `object not found - no match for id`.

    The superproject pins a commit; a shallow clone brings the tip of the default
    branch; the two are not the same object.
    """
    sub, pinned = make_submodule_repo(tmp_path)
    parent = make_parent_repo(tmp_path, sub)

    # The parent records the commit, not the branch.
    assert git("rev-parse", "HEAD:addons/mine", cwd=parent) == pinned

    service = GitService(tmp_path)
    repo = pygit2.Repository(str(parent))

    pending = await service.update_submodules(repo, "acme")

    assert pending == []
    assert (parent / "addons" / "mine" / "addon.py").read_text() == "pinned on v18.2\n"


async def test_the_fetch_stays_shallow(tmp_path: Path) -> None:
    """The whole point of leaving this to git: one commit, not the repository."""
    sub, _ = make_submodule_repo(tmp_path)
    parent = make_parent_repo(tmp_path, sub)

    service = GitService(tmp_path)
    await service.update_submodules(pygit2.Repository(str(parent)), "acme")

    checked_out = parent / "addons" / "mine"
    assert git("rev-list", "--count", "HEAD", cwd=checked_out) == "1"
    assert (parent / ".git" / "modules" / "addons" / "mine" / "shallow").exists()


async def test_a_submodule_that_cannot_be_fetched_costs_only_itself(tmp_path: Path) -> None:
    sub, _ = make_submodule_repo(tmp_path)
    parent = make_parent_repo(tmp_path, sub)

    unreachable = tmp_path / "gone"
    shutil.copytree(sub, unreachable)
    git("submodule", "add", "-q", f"file://{unreachable}", "addons/gone", cwd=parent)
    git("commit", "-qm", "add a second submodule", cwd=parent)

    # Everything that would let it resolve locally goes, so the update has to reach
    # the remote — and the remote is not there any more.
    shutil.rmtree(unreachable)
    shutil.rmtree(parent / "addons" / "gone")
    shutil.rmtree(parent / ".git" / "modules" / "addons" / "gone")

    service = GitService(tmp_path)
    pending = await service.update_submodules(pygit2.Repository(str(parent)), "acme")

    assert pending == [f"file://{unreachable}"]
    assert (parent / "addons" / "mine" / "addon.py").read_text() == "pinned on v18.2\n"


@pytest.mark.parametrize("url", ["git@github.com:org/lib.git", "https://github.com/org/lib.git"])
def test_a_key_is_found_by_the_url_it_was_created_for(tmp_path: Path, url: str) -> None:
    service = GitService(tmp_path)
    key_dir = service.submodule_key_dir("acme", url)
    key_dir.mkdir(parents=True)
    (key_dir / "url.txt").write_text(url)
    (key_dir / "id_ed25519").write_text("private")

    assert service.load_submodule_keys("acme")[url].exists()
