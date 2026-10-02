"""El trabajo que contesta si este servidor puede leer un repositorio, ejecutado de verdad.

Lo que faltaba. Las pruebas de alrededor comprobaban que los metodos existen y que la
sonda contesta bien, pero nadie ejecutaba el manejador entero — asi que un
`probe.probe(...)` donde `probe` ya era la funcion y no el modulo paso el despliegue y
reventaba en cada repositorio de cada entorno, con la pantalla diciendo «sin comprobar».

Un error que solo aparece al ejecutar la linea exige una prueba que la ejecute.
"""

from __future__ import annotations

from pathlib import Path
from unittest import mock

from dooservice_git.checkout import RepoAccess, RepoProbe
from dooservice_sdk.jobs.context import JobContext
from dooservice_sdk.jobs.handlers.git import RepoProbeJob
import pytest


class FakeConfig:
    def __init__(self, tmp_path: Path) -> None:
        self.data_dir = tmp_path
        self.projects_dir = tmp_path / "projects"


class FakeSDK:
    """Lo unico que el manejador toca del SDK: la configuracion y las rutas de las claves."""

    def __init__(self, tmp_path: Path) -> None:
        self.config = FakeConfig(tmp_path)

    @property
    def git(self):
        from dooservice_git.checkout import Git

        return Git(self.config.projects_dir)


async def nothing(stage: str, pct: int) -> None:
    return None


def a_context(tmp_path: Path, **args) -> JobContext:
    return JobContext(args=args, sdk=FakeSDK(tmp_path), progress=nothing)


@pytest.fixture
def answered():
    """La sonda contesta sin salir a la red: aqui se prueba el trabajo, no libgit2."""
    async def reachable(url: str, keys=(), token: str = "") -> RepoProbe:
        return RepoProbe(url, RepoAccess.REACHABLE, branches=["18.0", "19.0"], head="19.0")

    with mock.patch("dooservice_sdk.jobs.handlers.git.probe", reachable) as patched:
        yield patched


async def test_the_job_answers_one_line_per_repository(tmp_path: Path, answered) -> None:
    asked = ["git@github.com:acme/mine.git", "https://github.com/OCA/web"]

    reply = await RepoProbeJob().run(a_context(tmp_path, urls=asked, project_name="acme", sealed_token=""))

    assert [one["url"] for one in reply["probes"]] == asked, "y por la direccion que se pregunto"
    assert [one["access"] for one in reply["probes"]] == ["reachable", "reachable"]
    assert reply["probes"][0]["head"] == "19.0", "con las ramas, que es la segunda pregunta"


async def test_an_address_that_names_no_repository_is_answered_and_not_raised(tmp_path: Path) -> None:
    """Una direccion rara no puede tumbar la respuesta de las demas."""
    reply = await RepoProbeJob().run(
        a_context(tmp_path, urls=["file:///srv/otro-cliente"], project_name="acme", sealed_token="")
    )

    [one] = reply["probes"]
    assert one["access"] == "denied"
    assert one["detail"]


async def test_the_keys_it_tries_are_the_ones_a_checkout_would_try(tmp_path: Path, answered) -> None:
    """Su propia clave y luego la del proyecto: una se pega y la otra ya estaba pegada."""
    tried: list[list[Path]] = []
    original = RepoProbeJob.keys_for

    def note(ctx, project_name, url):
        found = original(ctx, project_name, url)
        tried.append(found)
        return found

    with mock.patch.object(RepoProbeJob, "keys_for", staticmethod(note)):
        await RepoProbeJob().run(
            a_context(tmp_path, urls=["git@github.com:acme/mine.git"], project_name="acme", sealed_token="")
        )

    assert len(tried[0]) == 2
    assert tried[0][0].name == "id_ed25519"
    assert tried[0][1] == tmp_path / "projects" / "acme" / "deploy_key" / "id_ed25519"


async def test_over_https_no_key_is_offered_at_all(tmp_path: Path, answered) -> None:
    """Una clave no es una credencial ahi, y ofrecerla levantaba `invalid credential type`."""
    assert RepoProbeJob.keys_for(a_context(tmp_path), "acme", "https://github.com/OCA/web") == []
