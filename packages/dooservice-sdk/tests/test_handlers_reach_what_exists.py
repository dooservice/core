"""Que lo que los trabajos llaman exista de verdad.

Un trabajo se ejecuta en el servidor de un cliente, no aquí: una llamada a un método que
no existe no la ve nadie hasta que alguien pulsa el botón, y entonces el error es
`'GitService' object has no attribute 'move_out_of_the_root'` en mitad de una
sincronización. Fue exactamente lo que pasó: la reescritura del servicio de git se llevó
dos métodos por delante y los trabajos siguieron llamándolos.

Esto no prueba lo que hacen; prueba que están.
"""

from __future__ import annotations

from pathlib import Path
import re

import dooservice_db_agent
from dooservice_sdk.git.service import GitService

SOURCE = Path(__file__).resolve().parents[1] / "src" / "dooservice_sdk"
HANDLERS = SOURCE / "jobs" / "handlers"


def reached(attribute: str) -> set[str]:
    """Cada `ctx.sdk.<attribute>.loquesea` que aparece en los trabajos."""
    found: set[str] = set()
    for source in HANDLERS.glob("*.py"):
        found |= set(re.findall(rf"sdk\.{attribute}\.([a-z_]+)", source.read_text()))
    return found


def offered(service: type) -> set[str]:
    """Lo que la clase ofrece: sus métodos y lo que se monta en su constructor."""
    instance = service(Path("/tmp/dooservice-does-not-matter"))
    return set(dir(instance))


def test_every_git_call_a_job_makes_is_a_thing_the_service_has() -> None:
    missing = reached("git") - offered(GitService)

    assert missing == set(), f"los trabajos llaman a lo que no existe: {sorted(missing)}"


def test_an_address_the_platform_will_not_fetch_is_refused() -> None:
    """`may_fetch` comparaba un bool contra None, así que decía que sí a todo: un
    `ext::sh -c` llega a una shell y un `file://` a otro proyecto del mismo disco."""
    service = GitService(Path("/tmp/dooservice-does-not-matter"))

    assert service.may_fetch("https://github.com/OCA/web") is True
    assert service.may_fetch("git@github.com:acme/mine.git") is True
    assert service.may_fetch("ext::sh -c evil") is False
    assert service.may_fetch("file:///srv/otro-cliente") is False


def test_a_test_environment_is_the_only_one_that_reads_from_this_disk() -> None:
    service = GitService(Path("/tmp/dooservice-does-not-matter"), accept_local=True)

    assert service.may_fetch("file:///srv/repos/mio") is True
    assert service.may_fetch("ext::sh -c evil") is False


def repository_calls() -> set[tuple[str, str]]:
    """Cada `<Algo>Repository.metodo(` escrito en cualquier parte del SDK."""
    found: set[tuple[str, str]] = set()
    for source in SOURCE.rglob("*.py"):
        found |= set(re.findall(r"\b([A-Z][A-Za-z]*Repository)\.([a-z_]+)\(", source.read_text()))
    return found


def test_every_repository_method_the_sdk_calls_is_a_method_that_exists() -> None:
    """Lo mismo que arriba pero con la base de datos del agente.

    Pasó de verdad: la sesión llamaba a `EnvironmentRepository.get_by_id`, que se llama
    `get`, y nadie se enteró hasta que un cliente abrió una sesión y la pantalla se quedó
    diciendo que estaba mirando el entorno.
    """
    missing = sorted(
        f"{name}.{method}"
        for name, method in repository_calls()
        if hasattr(dooservice_db_agent, name) and not hasattr(getattr(dooservice_db_agent, name), method)
    )

    assert missing == [], f"el SDK llama a lo que no existe: {missing}"


def test_the_repositories_the_sdk_names_are_repositories_the_agent_has() -> None:
    unknown = sorted({name for name, _ in repository_calls() if not hasattr(dooservice_db_agent, name)})

    assert unknown == [], f"repositorios que no exporta dooservice_db_agent: {unknown}"
