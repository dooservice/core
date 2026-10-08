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

from dooservice_git.checkout import Fetched, Git
from dooservice_git.errors import UnreadableAddressError
import pytest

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
    git = Git(Path("/tmp/dooservice-does-not-matter"))
    missing = sorted(chain for chain in reached("git") if not leads_somewhere(git, chain))

    assert missing == [], f"los trabajos llaman a lo que no existe: {missing}"


def test_an_address_the_platform_will_not_fetch_is_refused() -> None:
    """`may_fetch` comparaba un bool contra None, así que decía que sí a todo: un
    `ext::sh -c` llega a una shell y un `file://` a otro proyecto del mismo disco."""
    service = Git(Path("/tmp/dooservice-does-not-matter")).fetch

    assert service.may_fetch("https://github.com/OCA/web") is True
    assert service.may_fetch("git@github.com:acme/mine.git") is True
    assert service.may_fetch("ext::sh -c evil") is False
    assert service.may_fetch("file:///srv/otro-cliente") is False


def test_a_test_environment_is_the_only_one_that_reads_from_this_disk() -> None:
    service = Git(Path("/tmp/dooservice-does-not-matter"), accept_local=True).fetch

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


def results_read(attribute: str) -> set[tuple[str, str]]:
    """Cada `x = await ctx.sdk.<attribute>.algo(...)` y cada `x.campo` que se lee despues.

    Lo que faltaba: la prueba de arriba mira los metodos del servicio y no lo que
    devuelven. Renombrar un campo de un resultado dejaba los trabajos pidiendo el nombre
    viejo, y eso no se ve hasta que un servidor hace un pull.
    """
    found: set[tuple[str, str]] = set()
    for source in HANDLERS.glob("*.py"):
        text = source.read_text()
        for name, call in re.findall(rf"(\w+)\s*=\s*await ctx\.sdk\.{attribute}\.([a-z_.]+)\(", text):
            found |= {(call, field) for field in re.findall(rf"\b{name}\.([a-z_]+)\b", text)}
    return found


def test_every_field_a_job_reads_off_a_git_result_is_a_field_that_exists() -> None:
    git = Git(Path("/tmp/dooservice-does-not-matter"))
    returns = {
        "fetch.clone": Fetched(commit=""),
        "fetch.pull": Fetched(commit=""),
        "fetch.only_the_branch": "",
    }

    missing = sorted(
        f"{call} → .{field}"
        for call, field in results_read("git")
        if call in returns and not hasattr(returns[call], field)
    )

    assert missing == [], f"los trabajos leen campos que no existen: {missing}"
    assert leads_somewhere(git, "fetch.clone"), "y las llamadas que mira siguen existiendo"


async def test_a_clone_refuses_an_address_before_reaching_git(tmp_path: Path) -> None:
    """Nothing reaches pygit2 when the address names no repository: `ext::` would run a shell."""
    service = Git(tmp_path).fetch

    with pytest.raises(UnreadableAddressError):
        await service.clone("acme", "dev", "ext::sh -c evil", "main")
    assert not (tmp_path / "acme").exists()
