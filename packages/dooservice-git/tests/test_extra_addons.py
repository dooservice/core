"""Repositories the platform checks out beside the customer's code.

The point is what they are not: submodules. A consultancy can add the modules an
implementation needs — a partner's library, Enterprise, an OCA repository — without a
commit in a repository that may belong to the customer and may be read-only to them.

They live in a directory of their own —`extra-addons`, beside the customer's `addons`—
with one folder per repository, mounted apart inside the environment. Their working copy
is never written to, so nothing of ours ever shows up in their `git status`.
"""

from __future__ import annotations

from pathlib import Path
import subprocess

from dooservice_git.checkout import ExtraAddon, Git
import pytest

from dooservice_sdk.environments import modules as addons


@pytest.fixture(autouse=True)
def allow_file_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    """These origins are directories on this disk, which production never fetches."""
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "protocol.file.allow")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "always")


def run(*args: str, cwd: Path | None = None) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def a_repository_with(root: Path, module: str, branch: str = "main") -> Path:
    root.mkdir(parents=True)
    run("init", "-q", "-b", branch, str(root))
    (root / module).mkdir()
    (root / module / "__manifest__.py").write_text("{'name': 'demo'}\n")
    run("add", ".", cwd=root)
    run("-c", "user.email=a@b.c", "-c", "user.name=t", "commit", "-qm", "one", cwd=root)
    return root


@pytest.fixture
def project(tmp_path: Path) -> tuple[Git, Path]:
    """An environment with the customer's repository checked out, as it always is."""
    service = Git(tmp_path / "projects", accept_local=True)
    own = service.where.addons_dir("acme", "produccion")
    own.mkdir(parents=True)
    run("init", "-q", "-b", "main", str(own))
    return service, service.where.extra_dir("acme", "produccion")


async def test_an_added_repository_gets_its_own_folder(project, tmp_path: Path) -> None:
    service, extra = project
    origin = a_repository_with(tmp_path / "oca-web", "web_responsive")

    [result] = await service.extra.sync("acme", "produccion", [ExtraAddon(f"file://{origin}", branch="main")])

    assert result.ok is True, result.detail
    assert (extra / "oca-web" / "web_responsive" / "__manifest__.py").exists()


async def test_the_customer_s_repository_is_not_touched(project, tmp_path: Path) -> None:
    """Nothing the platform adds goes inside their working copy, so nothing has to be
    hidden from it either."""
    service, _ = project
    origin = a_repository_with(tmp_path / "mis-modulos", "mi_modulo")

    await service.extra.sync("acme", "produccion", [ExtraAddon(f"file://{origin}")])

    own = service.where.addons_dir("acme", "produccion")
    exclude = own / ".git" / "info" / "exclude"

    assert run("status", "--porcelain", cwd=own) == ""
    assert "dooservice" not in (exclude.read_text() if exclude.exists() else "")
    assert not (own / "mis-modulos").exists()


async def test_syncing_again_moves_it_to_the_tip_of_its_branch(project, tmp_path: Path) -> None:
    service, _ = project
    origin = a_repository_with(tmp_path / "libreria", "primero")
    addon = ExtraAddon(f"file://{origin}", branch="main")
    [first] = await service.extra.sync("acme", "produccion", [addon])

    (origin / "segundo").mkdir()
    (origin / "segundo" / "__manifest__.py").write_text("{}")
    run("add", ".", cwd=origin)
    run("-c", "user.email=a@b.c", "-c", "user.name=t", "commit", "-qm", "two", cwd=origin)
    [second] = await service.extra.sync("acme", "produccion", [addon])

    assert second.ok is True
    assert second.commit != first.commit


async def test_one_repository_nobody_can_read_does_not_cost_the_others(project, tmp_path: Path) -> None:
    """An expired credential on one addon should not leave an environment without the
    modules it was running yesterday."""
    service, extra = project
    good = a_repository_with(tmp_path / "bueno", "modulo_bueno")

    broken, working = await service.extra.sync(
        "acme",
        "produccion",
        [ExtraAddon(f"file://{tmp_path}/roto"), ExtraAddon(f"file://{good}")],
    )

    assert broken.ok is False
    assert broken.detail
    assert working.ok is True
    assert (extra / "bueno" / "modulo_bueno").exists()
    assert not (extra / "roto").exists()


async def test_an_addon_that_is_no_longer_wanted_is_removed(project, tmp_path: Path) -> None:
    service, extra = project
    origin = a_repository_with(tmp_path / "temporal", "modulo_temporal")
    await service.extra.sync("acme", "produccion", [ExtraAddon(f"file://{origin}")])

    await service.extra.sync("acme", "produccion", [])

    assert not (extra / "temporal").exists()
    assert service.where.addons_dir("acme", "produccion").exists()


def test_the_two_trees_are_told_to_odoo_as_two_paths(tmp_path: Path) -> None:
    """What ends up in `addons_path`, which is the only thing Odoo actually reads.

    Theirs comes first: an addon the platform added should never quietly replace a module
    of the customer's own.
    """
    (tmp_path / "addons" / "mi_modulo").mkdir(parents=True)
    (tmp_path / "addons" / "mi_modulo" / "__manifest__.py").write_text("{}")
    (tmp_path / "addons" / "vendor" / "otro").mkdir(parents=True)
    (tmp_path / "addons" / "vendor" / "otro" / "__manifest__.py").write_text("{}")
    (tmp_path / "extra-addons" / "oca-web" / "web_responsive").mkdir(parents=True)
    (tmp_path / "extra-addons" / "oca-web" / "web_responsive" / "__manifest__.py").write_text("{}")

    assert addons.scan_both(tmp_path) == [
        "/mnt/addons",
        "/mnt/addons/vendor",
        "/mnt/extra-addons/oca-web",
    ]


def test_an_environment_with_nothing_added_says_only_what_is_theirs(tmp_path: Path) -> None:
    (tmp_path / "addons" / "mi_modulo").mkdir(parents=True)
    (tmp_path / "addons" / "mi_modulo" / "__manifest__.py").write_text("{}")

    assert addons.scan_both(tmp_path) == ["/mnt/addons"]


def test_two_repositories_called_the_same_do_not_share_a_folder() -> None:
    """`OCA/web` y `acme/web` son dos repositorios. Con el nombre a secas eran una sola
    carpeta, y el segundo checkout borraba el primero."""
    oca = ExtraAddon("https://github.com/OCA/web", "17.0", "oca-web-1234abcd")
    acme = ExtraAddon("https://github.com/acme/web", "17.0", "acme-web-5678efgh")

    assert oca.directory != acme.directory


def test_a_repository_is_described_the_way_the_job_describes_one() -> None:
    """El trabajo manda `url`, `branch` y `slug` en ese orden. Cuando el tercer campo era
    otra cosa, sincronizar moría con `'str' object has no attribute 'exists'` — dentro del
    servidor del cliente, donde nadie lo vio hasta que pulsó el botón."""
    addon = ExtraAddon("https://github.com/OCA/web", "17.0", "oca-web-1234abcd")

    assert (addon.url, addon.branch, addon.slug) == (
        "https://github.com/OCA/web", "17.0", "oca-web-1234abcd",
    )
    assert addon.directory == "oca-web-1234abcd"


async def test_bringing_in_one_repository_leaves_the_others_where_they_are(project, tmp_path: Path) -> None:
    """Añadir uno no es revisar el entorno entero: ni se vuelven a traer los demás, ni se
    barre nada, porque nada más ha cambiado."""
    service, extra = project
    uno = a_repository_with(tmp_path / "uno", "modulo_uno")
    otro = a_repository_with(tmp_path / "otro", "modulo_otro")
    wanted = [ExtraAddon(f"file://{uno}", "main", "uno"), ExtraAddon(f"file://{otro}", "main", "otro")]
    await service.extra.sync("acme", "produccion", wanted)

    recien = a_repository_with(tmp_path / "recien", "modulo_recien")
    wanted.append(ExtraAddon(f"file://{recien}", "main", "recien"))
    results = await service.extra.sync("acme", "produccion", wanted, only_url=f"file://{recien}")

    assert [result.url for result in results] == [f"file://{recien}"], "solo se trajo el nuevo"
    assert (extra / "recien" / "modulo_recien").exists()
    assert (extra / "uno" / "modulo_uno").exists(), "y los de antes siguen donde estaban"
    assert (extra / "otro" / "modulo_otro").exists()


async def test_asking_for_all_of_them_still_sweeps_what_nobody_wants(project, tmp_path: Path) -> None:
    """La revisión completa sigue quitando lo que ya no está en la lista: es su trabajo."""
    service, extra = project
    origen = a_repository_with(tmp_path / "temporal", "modulo_temporal")
    await service.extra.sync("acme", "produccion", [ExtraAddon(f"file://{origen}", "main", "temporal")])

    await service.extra.sync("acme", "produccion", [])

    assert not (extra / "temporal").exists()
