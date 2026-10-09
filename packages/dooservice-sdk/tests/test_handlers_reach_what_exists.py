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

from dooservice_git.checkout import Fetched, Git, GitBackend
from dooservice_git.checkout.through_gitd.fetch import GitdFetch
from dooservice_git.checkout.through_gitd.submodules import GitdSubmodules

import dooservice_db_agent

SOURCE = Path(__file__).resolve().parents[1] / "src" / "dooservice_sdk"
HANDLERS = SOURCE / "jobs" / "handlers"


def reached(attribute: str) -> set[str]:
    """Cada cadena `ctx.sdk.<attribute>.lo.que.sea` que aparece en los trabajos, entera."""
    found: set[str] = set()
    for source in HANDLERS.glob("*.py"):
        found |= set(re.findall(rf"sdk\.{attribute}\.([a-z_]+(?:\.[a-z_]+)*)", source.read_text()))
    return found


def leads_somewhere(root: object, chain: str) -> bool:
    held = root
    for step in chain.split("."):
        if not hasattr(held, step):
            return False
        held = getattr(held, step)
    return True


def test_every_git_call_a_job_makes_is_a_thing_that_exists() -> None:
    """Y la cadena entera, no solo su primer tramo: `sdk.git.keys.for_project` son tres."""
    git = Git(Path("/tmp/dooservice-does-not-matter"), Path("/tmp/gitd.sock"))
    missing = sorted(chain for chain in reached("git") if not leads_somewhere(git, chain))

    assert missing == [], f"los trabajos llaman a lo que no existe: {missing}"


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


def backend_of(git: Git) -> GitBackend:
    """What `await sdk.git.backend()` hands a job, without asking gitd whether it answers."""
    return GitBackend(
        fetch=GitdFetch(git.where, git.credentials, git.workspaces),
        submodules=GitdSubmodules(git.where, git.credentials, git.workspaces),
    )


def test_every_backend_call_a_job_makes_is_a_thing_that_exists() -> None:
    backend = backend_of(Git(Path("/tmp/dooservice-does-not-matter"), Path("/tmp/gitd.sock")))
    called: set[str] = set()
    for source in HANDLERS.glob("*.py"):
        called |= set(re.findall(r"\bbackend\.([a-z_]+\.[a-z_]+)\(", source.read_text()))
    missing = sorted(chain for chain in called if not leads_somewhere(backend, chain))

    assert called, "the handlers make backend calls, and this has to see them"
    assert missing == [], f"los trabajos llaman a lo que no existe: {missing}"


def test_every_field_a_job_reads_off_a_git_result_is_a_field_that_exists() -> None:
    fields: set[str] = set()
    for source in HANDLERS.glob("*.py"):
        text = source.read_text()
        for name in re.findall(r"(\w+)\s*=\s*await backend\.fetch\.(?:clone|pull)\(", text):
            fields |= set(re.findall(rf"\b{name}\.([a-z_]+)\b", text))
    missing = sorted(field for field in fields if not hasattr(Fetched(commit=""), field))

    assert fields, "the handlers read results, and this has to see them"
    assert missing == [], f"los trabajos leen campos que no existen: {missing}"
