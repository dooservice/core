"""Whether a repository can be read, asked of the repository itself.

The behaviour this protects is the one a partner reported: every submodule was treated as
private, so the platform asked for a deploy key on `OCA/web` — which needs none — and
offered the same key for `odoo/enterprise`, where nobody outside Odoo can install one.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pygit2
import pytest

from dooservice_sdk.errors import ProjectKeyMissingError, RepositoryNotReadError
from dooservice_sdk.git import GitService
from dooservice_sdk.git.repos import Address, Refs, RepoAccess, RepoProbe, credentials, probe, reason


def test_the_two_shapes_of_address_are_taken_and_nothing_else() -> None:
    """The address is used as it was written; what is not one of these two is refused."""
    assert Address.understood("git@github.com:OCA/web.git") is True
    assert Address.understood("https://github.com/OCA/web") is True

    assert Address.understood("file:///srv/repos/mine") is False
    assert Address.understood("ext::sh -c evil") is False
    assert Address.understood("  ") is False
    assert Address.understood("git@github.com:OCA/web.git; rm -rf /") is False


def test_a_token_and_a_key_are_objects_rather_than_strings_on_a_command_line() -> None:
    assert isinstance(credentials(token="ghp_whatever"), pygit2.RemoteCallbacks)
    assert credentials() is None
    assert credentials(key=Path("/nowhere/id_ed25519")) is None


def test_being_asked_for_a_credential_means_not_public() -> None:
    """Private and non-existent look identical from outside, and saying otherwise would
    send somebody hunting for a typo that is not there."""
    said = reason(pygit2.GitError("remote authentication required but no callback set"))

    assert said == "not public: it needs a credential, or it does not exist"


def test_a_refused_credential_says_so_rather_than_blaming_the_address() -> None:
    assert reason(pygit2.GitError("too many redirects or authentication replays")) == (
        "the credential offered was refused"
    )


async def test_an_address_nobody_accepts_is_refused_without_reaching_the_network() -> None:
    answer = await probe("file:///srv/repos/mine")

    assert answer.access is RepoAccess.DENIED
    assert "git@host:owner/repo" in answer.detail


def ref(name: str, symref_target: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(name=name, symref_target=symref_target)


REFS = [
    ref("HEAD", "refs/heads/18.0"),
    ref("refs/heads/17.0"),
    ref("refs/heads/18.0"),
    ref("refs/tags/v1"),
]


def test_the_branches_come_from_the_same_question_as_the_access() -> None:
    """Asking a repository what it takes to read it already answers which branches it
    has, so nobody has to type one from memory."""
    assert Refs.branches(REFS) == ["17.0", "18.0"]
    assert Refs.head(REFS) == "18.0"


def test_a_remote_that_names_no_head_is_not_invented_one() -> None:
    assert Refs.head([ref("refs/heads/main")]) == ""


@pytest.mark.docker
async def test_github_is_asked_for_real() -> None:
    """Against GitHub itself, because the whole design rests on its answers.

    Over HTTPS a public repository answers with no credential at all. The same repository
    written as `git@` does not, and that is not a mistake to paper over: GitHub refuses an
    SSH connection carrying no key whatever the repository's visibility, so an SSH address
    is answered by the key or not at all.
    """
    public = await probe("https://github.com/OCA/web")
    same_over_ssh = await probe("git@github.com:OCA/web.git")
    partner_only = await probe("https://github.com/odoo/enterprise")

    assert public.access is RepoAccess.PUBLIC
    assert public.head in public.branches
    assert "16.0" in public.branches
    assert same_over_ssh.access is RepoAccess.DENIED
    assert partner_only.access is RepoAccess.DENIED
    assert "credential" in partner_only.detail


@pytest.mark.docker
async def test_an_ssh_address_is_answered_by_the_key(tmp_path: Path) -> None:
    """Which is how a submodule written as `git@…` is read in production: with the key
    of the project, the one a deploy key installs."""
    key = Path.home() / ".ssh" / "id_ed25519_github"
    if not key.exists():
        pytest.skip("this machine has no GitHub key to try")

    answer = await probe("git@github.com:OCA/web.git", keys=[key])

    assert answer.access is RepoAccess.REACHABLE


def test_a_key_says_which_project_it_belongs_to(tmp_path: Path) -> None:
    """Es lo que se lee en la lista de claves de despliegue de GitHub. Con varias
    instaladas, "dooservice-submodule" no distinguía una de otra."""
    service = GitService(tmp_path)

    project = service.setup_project_key("acme")
    submodule = service.setup_submodule_key("acme", "git@github.com:acme/mine.git")

    assert project["public_key"].endswith("dooservice-acme-deploy")
    assert submodule["public_key"].endswith("dooservice-acme-deploy")


async def test_every_key_is_tried_the_way_a_checkout_tries_them(tmp_path: Path) -> None:
    """El caso que apareció en producción: un submódulo con clave propia que en GitHub
    está autorizado con la del proyecto. Clonaba todos los días y el sondeo decía
    "denegado", así que la pantalla pedía autorizar una clave ya instalada.

    Aquí la primera clave no existe y la segunda sí; lo que se comprueba es que se llega
    a la segunda, no que GitHub conteste.
    """
    asked: list[Path | None] = []

    async def note(url: str, key: Path | None = None, token: str = "") -> RepoProbe:
        asked.append(key)
        return RepoProbe(url, RepoAccess.DENIED, "no")

    second = tmp_path / "id_ed25519"
    second.write_text("clave")

    with mock.patch("dooservice_sdk.git.repos.ask", note):
        await probe("git@github.com:acme/mine.git", keys=[tmp_path / "no-esta", second])

    assert asked == [second], "solo la que existe llega a preguntarse, y se pregunta"


async def test_a_public_repository_still_costs_no_key_at_all(tmp_path: Path) -> None:
    asked: list[Path | None] = []

    async def note(url: str, key: Path | None = None, token: str = "") -> RepoProbe:
        asked.append(key)
        return RepoProbe(url, RepoAccess.REACHABLE)

    key = tmp_path / "id_ed25519"
    key.write_text("clave")

    with mock.patch("dooservice_sdk.git.repos.ask", note):
        answer = await probe("https://github.com/OCA/web", keys=[key])

    assert answer.access is RepoAccess.PUBLIC
    assert asked == [None], "se preguntó sin nada y no hizo falta seguir"


def test_a_key_is_never_offered_over_https_nor_a_token_over_ssh(tmp_path: Path) -> None:
    """Ofrecer una clave por HTTPS levanta `TypeError: invalid credential type`, que no es
    `GitError` y por tanto no lo recogía nadie: se llevaba por delante el trabajo entero
    antes de llegar a la dirección que sí funciona. Fue lo que dejó trece submódulos
    pidiendo autorizar claves que ya estaban puestas."""
    key = tmp_path / "id_ed25519"
    key.write_text("clave")
    (tmp_path / "id_ed25519.pub").write_text("clave pública")

    assert credentials(key=key, url="https://github.com/acme/mine") is None
    assert credentials(token="ghp_x", url="git@github.com:acme/mine.git") is None
    assert credentials(key=key, url="git@github.com:acme/mine.git") is not None
    assert credentials(token="ghp_x", url="https://github.com/acme/mine") is not None


async def test_asking_over_https_with_only_keys_answers_instead_of_exploding(tmp_path: Path) -> None:
    """Y si algo se cuela igualmente, contesta por esa dirección en vez de tumbar el
    trabajo: el resto de repositorios del mismo entorno no tienen la culpa."""
    key = tmp_path / "id_ed25519"
    key.write_text("clave")
    (tmp_path / "id_ed25519.pub").write_text("clave pública")

    answer = await probe("https://github.com/contoso/does-not-exist-anywhere", keys=[key])

    assert answer.access is RepoAccess.DENIED
    assert answer.detail


@pytest.mark.docker
async def test_a_private_repository_over_https_with_a_key_does_not_kill_the_job() -> None:
    """Contra GitHub, que es donde apareció: una dirección HTTPS de un repositorio privado
    preguntada con claves SSH."""
    key = Path.home() / ".ssh" / "id_ed25519_github"
    if not key.exists():
        pytest.skip("this machine has no GitHub key to try")

    answer = await probe("https://github.com/contoso/odoo-facturacion", keys=[key])

    assert answer.access is RepoAccess.DENIED
    assert "invalid credential type" not in answer.detail


def test_a_project_without_its_key_says_so_instead_of_blaming_ssh(tmp_path: Path) -> None:
    """Ofrecer una clave que no está en disco se contesta con `remote rejected
    authentication: Failed getting response`, un mensaje sobre SSH que no dice nada de lo
    que falta. Clonar y traer el código lo comprueban antes de intentarlo."""
    service = GitService(tmp_path)

    with pytest.raises(ProjectKeyMissingError) as refused:
        service.callbacks("acme")

    assert "no deploy key on this server" in str(refused.value)
    assert "acme" in str(refused.value)


def test_a_private_half_without_its_public_half_is_not_a_key_either(tmp_path: Path) -> None:
    """libgit2 quiere las dos mitades: con solo la privada, la conexión se rechaza igual
    y por el mismo motivo ilegible."""
    service = GitService(tmp_path)
    (tmp_path / "acme" / "deploy_key").mkdir(parents=True)
    (tmp_path / "acme" / "deploy_key" / "id_ed25519").write_text("privada")

    with pytest.raises(ProjectKeyMissingError):
        service.callbacks("acme")


def test_with_both_halves_there_is_something_to_authenticate_with(tmp_path: Path) -> None:
    service = GitService(tmp_path)
    service.setup_project_key("acme")

    assert service.callbacks("acme") is not None


async def test_a_clone_that_fails_says_what_it_tried_and_against_what(tmp_path: Path) -> None:
    """`remote rejected authentication: Failed getting response` no dice con qué clave se
    intentó ni contra qué repositorio, y sin eso no hay nada que mirar: hubo que pedir
    tres veces los mismos datos a mano para averiguarlo."""
    service = GitService(tmp_path)
    service.setup_project_key("riverside")

    with pytest.raises(RepositoryNotReadError) as failed:
        await service.clone("riverside", "produccion", "git@github.com:acme/nope.git", "main")

    assert "git@github.com:acme/nope.git" in str(failed.value)
    assert "deploy_key" in str(failed.value)
