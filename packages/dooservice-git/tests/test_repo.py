"""Qué repositorio nombra una dirección, y en qué dirección se alcanza un repositorio.

Estas pruebas están aquí y no en cada lado de la plataforma porque la regla está aquí: el
orquestador y el agente leen una dirección igual, y un cambio llega a los dos a la vez.
"""

from __future__ import annotations

from dooservice_git import Repo


def named(url: str) -> Repo:
    """The repository an address names, for a test that wrote one that names one."""
    repo = Repo.of(url)
    assert repo is not None, url
    return repo


def test_the_same_repository_written_two_ways_is_one_repository() -> None:
    """Lo que estaba roto: dos formas de escribirlo daban dos filas, dos claves y dos clones."""
    ssh = named("git@github.com:OCA/web.git")
    https = named("https://github.com/OCA/web")

    assert ssh == https
    assert ssh.https == "https://github.com/oca/web", "una identidad, un valor guardado"
    assert hash(ssh) == hash(https), "sirve de clave en un diccionario"


def test_how_it_was_written_does_not_change_what_it_is() -> None:
    written = (
        "https://github.com/OCA/Web/",
        "https://github.com/oca/web",
        "git@github.com:OCA/web.git",
        "git@github.com:oca/web",
    )

    assert len({named(url) for url in written}) == 1


def test_the_transport_is_chosen_when_it_is_fetched_and_not_when_it_is_stored() -> None:
    repo = named("https://github.com/OCA/web")

    assert repo.ssh == "git@github.com:oca/web.git", "lo que entiende una clave de despliegue"
    assert repo.https == "https://github.com/oca/web", "lo que entiende un token, y un navegador"
    assert repo.path == "oca/web", "lo que pide la API de GitHub, que ya sabe el host"


def test_what_is_stored_reads_back_as_what_it_was() -> None:
    """Lo guardado sigue siendo una URL, asi que se relee con lo mismo que lo escribio."""
    repo = named("git@github.com:OCA/web.git")

    assert named(repo.https) == repo


def test_an_address_that_names_no_repository_is_not_one() -> None:
    assert Repo.of("file:///srv/otro-cliente") is None
    assert Repo.of("https://github.com") is None, "sin dueño ni nombre no hay repositorio"
    assert Repo.of("https://github.com/OCA") is None, "falta el nombre"
    assert Repo.of("https://github.com/OCA/web/tree/17.0") is None, "eso es una página, no un repo"


def test_a_folder_is_its_own_name_and_un_directorio_es_su_identidad_entera() -> None:
    repo = named("git@github.com:OCA/web.git")

    assert repo.folder == "web"
    assert repo.slug == "github-com-oca-web"
    assert repo.slug == named("https://github.com/OCA/web").slug, "una identidad, un directorio"
    assert repo.slug != named("https://github.com/acme/web").slug, "y dos duenos, dos directorios"
    assert named("https://github.com/OCA/web,x").slug.isascii()
    assert "," not in named("https://github.com/OCA/web,x").slug, "addons_path separa por comas"


def test_an_address_that_is_not_a_repository_needs_no_list_of_forbidden_things() -> None:
    """Le faltan partes, asi que no llega a ser un repositorio. No hay nada que prohibir."""
    assert Repo.of("file:///srv/otro-cliente") is None, "el disco del propio servidor: sin host"
    assert Repo.of("ext::sh -c evil") is None, "una shell: sin host"
    assert Repo.of("https://github.com/OCA/web/tree/17.0") is None, "una pagina: el nombre no es uno"
    assert Repo.of("https://github.com/OCA") is None, "sin nombre"
    assert Repo.of("  ") is None
