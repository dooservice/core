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
    """Su propia clave y luego la del proyecto: un submodulo puede tener la suya y abrirse
    igual con la del proyecto, que es lo que pasa cuando la del proyecto es la que alguien
    pego en GitHub. Preguntar solo con la primera decia «denegado» en repositorios que
    clonan todos los dias."""
    suya = tmp_path / "projects" / "acme" / "submodule_keys" / "github-com-acme-mine"
    suya.mkdir(parents=True)
    (suya / "repo.txt").write_text("https://github.com/acme/mine")
    (suya / "id_ed25519").write_text("private")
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


async def test_a_key_written_before_they_were_named_by_repository_sigue_usandose(tmp_path: Path) -> None:
    """Las claves de los servidores en marcha estan bajo el hash de la direccion.

    Construir la ruta nueva a mano las dejaba invisibles, y un repositorio que clona todos
    los dias contestaba «esperando clave» con su clave autorizada en GitHub hace meses.
    """
    antigua = tmp_path / "projects" / "acme" / "submodule_keys" / "a1b2c3d4e5f6a7b8"
    antigua.mkdir(parents=True)
    (antigua / "url.txt").write_text("git@github.com:acme/mine.git")
    (antigua / "id_ed25519").write_text("private")

    found = RepoProbeJob.keys_for(a_context(tmp_path), "acme", "git@github.com:acme/mine.git")

    assert found[0] == antigua / "id_ed25519", "la suya, bajo el nombre con el que se escribio"
    assert found[1].parent.name == "deploy_key", "y luego la del proyecto"


async def test_without_its_own_key_only_the_project_key_is_offered(tmp_path: Path) -> None:
    found = RepoProbeJob.keys_for(a_context(tmp_path), "acme", "git@github.com:acme/nueva.git")

    assert [path.parent.name for path in found] == ["deploy_key"]
