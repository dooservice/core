"""Un contenedor no aprende montajes nuevos: hay que rehacerlo.

Los entornos creados antes de que los addons vivieran en dos directorios siguen sin ver
ninguno de los dos, y desde fuera parece un problema de permisos o de clonado: los
ficheros están en el servidor, escritos donde toca, y Odoo no los carga. La migración que
se prueba aquí rehace esos contenedores, y nada más que eso — ni borra directorios ni se
lleva por delante el volumen con los datos, que es lo único irrecuperable.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
import uuid

import pytest

from dooservice_models import (
    ODOO_ADDONS_DIR,
    ContainerInfo,
    ContainerSpec,
    ContainerState,
    Environment,
    EnvironmentMode,
    Project,
    ProxyConfig,
)
from dooservice_sdk.bootstrap import PgDogConfig, PostgresProvisioning
from dooservice_sdk.environments import service as service_module
from dooservice_sdk.environments.odoo_conf import read_addons_path
from dooservice_sdk.environments.service import EnvironmentService

from .offline_docker import OfflineDocker

VIEJO = "container-viejo"
#: Where the platform once checked out what it added beside the repository.
EXTRA_ADDONS = "/mnt/extra-addons"


class DockerDoble(OfflineDocker):
    def __init__(self, mounts: dict[str, set[str]], state: ContainerState = ContainerState.RUNNING) -> None:
        super().__init__()
        self.mounts = mounts
        self.state = state
        self.stopped: list[str] = []
        self.removed: list[tuple[str, bool]] = []
        self.started: list[str] = []
        self.created = 0

    async def container_present(self, container_id: str) -> bool:
        return container_id in self.mounts

    async def mounts_of(self, container_id: str) -> set[str]:
        return self.mounts.get(container_id, set())

    async def inspect_container(self, container_id: str) -> ContainerInfo:
        return ContainerInfo(id=container_id, name=container_id, image="odoo", state=self.state, status="")

    async def stop_container(self, container_id: str, timeout: int = 10) -> None:
        self.stopped.append(container_id)

    async def remove_container(self, container_id: str, force: bool = False, volumes: bool = True) -> None:
        self.removed.append((container_id, volumes))

    async def create_container(self, spec: ContainerSpec) -> str:
        self.created += 1
        return f"container-nuevo-{self.created}"

    async def start_container(self, container_id: str) -> None:
        self.started.append(container_id)


def un_proyecto() -> Project:
    ahora = datetime.now(UTC)
    return Project(
        id=uuid.uuid4(),
        name="acme",
        has_repository=True,
        created_at=ahora,
        updated_at=ahora,
    )


def un_entorno(project_id: uuid.UUID, container_id: str = VIEJO) -> Environment:
    return Environment(
        id=uuid.uuid4(),
        name="produccion",
        project_id=project_id,
        mode=EnvironmentMode.PRODUCTION,
        container_id=container_id,
    )


@pytest.fixture
def montado(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Un servidor con un proyecto y un entorno, y la base de datos contestada en memoria."""
    project = un_proyecto()
    environment = un_entorno(project.id)
    guardados: list[tuple[uuid.UUID, str]] = []

    async def list_all() -> list[Environment]:
        return [environment]

    async def get_by_id(project_id: uuid.UUID) -> Project:
        return project

    async def get_or_default() -> ProxyConfig:
        return ProxyConfig()

    async def update_container_id(environment_id: uuid.UUID, container_id: str) -> None:
        guardados.append((environment_id, container_id))

    monkeypatch.setattr(service_module.EnvironmentRepository, "list_all", staticmethod(list_all))
    monkeypatch.setattr(service_module.EnvironmentRepository, "update_container_id", staticmethod(update_container_id))
    monkeypatch.setattr(service_module.ProjectRepository, "get_by_id", staticmethod(get_by_id))
    monkeypatch.setattr(service_module.ProxyConfigRepository, "get_or_default", staticmethod(get_or_default))

    env_dir = tmp_path / project.name / environment.name
    (env_dir / "addons" / "ventas").mkdir(parents=True)
    (env_dir / "addons" / "ventas" / "__manifest__.py").write_text("{}")

    def servicio(docker: DockerDoble) -> EnvironmentService:
        return EnvironmentService(
            docker,
            pgdog=PgDogConfig(docker, tmp_path / "pgdog"),
            pg=PostgresProvisioning(docker),
            projects_dir=tmp_path,
        )

    return SimpleNamespace(
        project=project,
        environment=environment,
        env_dir=env_dir,
        guardados=guardados,
        servicio=servicio,
    )


async def test_recrea_el_contenedor_al_que_le_falta_el_montaje(montado) -> None:
    docker = DockerDoble({VIEJO: {"/var/lib/odoo"}})

    remontados = await montado.servicio(docker).remount_addons()

    assert [(line.environment, line.outcome) for line in remontados] == [("produccion", "rebuilt")]
    assert docker.stopped == [VIEJO]
    assert docker.created == 1
    assert docker.started == ["container-nuevo-1"]
    assert montado.guardados == [(montado.environment.id, "container-nuevo-1")]


async def test_no_se_lleva_el_volumen_de_datos(montado) -> None:
    """Lo único que no se puede rehacer es la base de datos del entorno."""
    docker = DockerDoble({VIEJO: {"/var/lib/odoo"}})

    await montado.servicio(docker).remount_addons()

    assert docker.removed == [(VIEJO, False)]


async def test_no_toca_el_que_ya_esta_bien(montado) -> None:
    docker = DockerDoble({VIEJO: {"/var/lib/odoo", ODOO_ADDONS_DIR}})

    assert [line.outcome for line in await montado.servicio(docker).remount_addons()] == ["already mounted"]
    assert docker.stopped == []
    assert docker.created == 0


async def test_recrea_al_que_solo_montaba_el_repositorio(montado) -> None:
    """El reparto anterior: un solo árbol, el del cliente, colgado de extra-addons."""
    docker = DockerDoble({VIEJO: {"/var/lib/odoo", EXTRA_ADDONS}})

    assert [line.outcome for line in await montado.servicio(docker).remount_addons()] == ["rebuilt"]


async def test_un_proyecto_sin_repositorio_no_necesita_montajes(montado) -> None:
    montado.project.has_repository = False
    docker = DockerDoble({VIEJO: {"/var/lib/odoo"}})

    assert [line.outcome for line in await montado.servicio(docker).remount_addons()] == ["already mounted"]


async def test_un_entorno_parado_se_queda_parado(montado) -> None:
    docker = DockerDoble({VIEJO: {"/var/lib/odoo"}}, state=ContainerState.EXITED)

    await montado.servicio(docker).remount_addons()

    assert docker.created == 1
    assert docker.started == []


async def test_reapunta_el_addons_path_a_lo_que_hay_en_disco(montado) -> None:
    """El conf viejo nombra rutas que ya no existen; el nuevo, las que sí."""
    conf = montado.env_dir / "config" / "odoo.conf"
    conf.parent.mkdir(parents=True, exist_ok=True)
    conf.write_text("[options]\naddons_path = /mnt/addons-antiguos\n")

    await montado.servicio(DockerDoble({VIEJO: {"/var/lib/odoo"}})).remount_addons()

    assert read_addons_path(conf) == [ODOO_ADDONS_DIR]


async def test_un_contenedor_rehecho_por_fuera_se_encuentra_por_su_nombre(montado) -> None:
    """La fila se quedó con un identificador que ya no existe, que es como un entorno
    acaba pareciendo que no tiene contenedor."""
    nombre = f"odoo_{montado.environment.id.hex}"
    docker = DockerDoble({nombre: {"/var/lib/odoo", EXTRA_ADDONS}})

    informe = await montado.servicio(docker).remount_addons()

    assert [line.outcome for line in informe] == ["rebuilt"]
    assert docker.stopped == [nombre]


async def test_un_entorno_sin_contenedor_se_dice(montado) -> None:
    informe = await montado.servicio(DockerDoble({})).remount_addons()

    assert [line.outcome for line in informe] == ["no container"]
