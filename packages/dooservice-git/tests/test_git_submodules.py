from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

from dooservice_git import Repo
from dooservice_git.checkout import Git
import pygit2
import pytest


@pytest.fixture(autouse=True)
def allow_file_submodules(monkeypatch: pytest.MonkeyPatch) -> None:
    """These fixtures are repositories on this disk, which production never fetches.

    git has refused `file://` submodules since CVE-2022-39253, and the service refuses
    any address that is not `git@host:owner/repo` or `https://host/owner/repo` — both
    permissions are granted to the test and to nothing else."""
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "protocol.file.allow")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "always")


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

    service = Git(tmp_path, accept_local=True)
    repo = pygit2.Repository(str(parent))

    pending = await service.submodules.update(repo, "acme")

    assert pending == []
    assert (parent / "addons" / "mine" / "addon.py").read_text() == "pinned on v18.2\n"


async def test_the_fetch_brings_the_pinned_commit_and_not_a_branch_tip(tmp_path: Path) -> None:
    """One commit is asked for, and it is the one the superproject recorded.

    Shallow is attempted and quietly given up where the transport refuses it — a
    repository served from this disk does — so what is pinned here is the commit, not
    how much history came with it.
    """
    sub, pinned = make_submodule_repo(tmp_path)
    parent = make_parent_repo(tmp_path, sub)

    service = Git(tmp_path, accept_local=True)
    await service.submodules.update(pygit2.Repository(str(parent)), "acme")

    checked_out = parent / "addons" / "mine"
    assert git("rev-parse", "HEAD", cwd=checked_out) == pinned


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

    service = Git(tmp_path, accept_local=True)
    pending = await service.submodules.update(pygit2.Repository(str(parent)), "acme")

    assert pending == [f"file://{unreachable}"]
    assert (parent / "addons" / "mine" / "addon.py").read_text() == "pinned on v18.2\n"


@pytest.mark.parametrize("written", ["git@github.com:org/lib.git", "https://github.com/ORG/lib"])
def test_a_key_is_found_by_which_repository_it_opens(tmp_path: Path, written: str) -> None:
    """Escrito como se escriba: la clave se guarda y se busca por el repositorio."""
    service = Git(tmp_path, accept_local=True)
    service.keys.for_repo("acme", Repo.of(written))

    found = service.keys.of_project("acme")

    assert found[Repo.of("https://github.com/org/lib")].exists()


def test_a_key_written_before_they_were_named_by_repository_sigue_encontrandose(tmp_path: Path) -> None:
    """Nombradas por el hash de la direccion: un servidor antiguo no remigra nada."""
    service = Git(tmp_path, accept_local=True)
    antigua = tmp_path / "acme" / "submodule_keys" / "a1b2c3d4e5f6a7b8"
    antigua.mkdir(parents=True)
    (antigua / "url.txt").write_text("git@github.com:org/lib.git")
    (antigua / "id_ed25519").write_text("private")

    assert service.keys.of_project("acme")[Repo.of("https://github.com/org/lib")] == antigua / "id_ed25519"
