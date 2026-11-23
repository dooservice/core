"""A container does not learn new mounts: it has to be made again.

Environments created before the addons lived in two folders still see neither, and from
outside it looks like a permissions or a cloning problem: the files are on the server,
written where they belong, and Odoo does not load them. The migration tested here
remakes those containers and nothing more — it deletes no folder and does not take the
data volume with it, the one thing that cannot be recovered.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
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
from dooservice_sdk.environments.odoo_conf import OdooConf
from dooservice_sdk.environments.service import EnvironmentService

from .offline_docker import OfflineDocker

OLD = "container-old"
#: Where the platform once checked out what it added beside the repository.
EXTRA_ADDONS = "/mnt/extra-addons"


class MountingDocker(OfflineDocker):
    def __init__(self, mounts: dict[str, set[str]], state: ContainerState = ContainerState.RUNNING) -> None:
        super().__init__()
        self.mounts = mounts
        self.state = state
        self.stopped: list[str] = []
        self.removed: list[tuple[str, bool]] = []
        self.started: list[str] = []
        self.created = 0

    async def networks_labelled(self, label: str) -> list[str]:
        return []

    async def subnets(self) -> list[str]:
        return []

    async def create_subnet_network(self, name: str, subnet: str, labels: dict[str, str]) -> None:
        return None

    async def networks_of(self, container_id: str) -> set[str]:
        return set()

    async def connect_container(self, network_name: str, container_id: str) -> None:
        return None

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
        return f"container-new-{self.created}"

    async def start_container(self, container_id: str) -> None:
        self.started.append(container_id)


def a_project() -> Project:
    now = datetime.now(UTC)
    return Project(id=uuid.uuid4(), name="acme", has_repository=True, created_at=now, updated_at=now)


def an_environment(project_id: uuid.UUID, container_id: str = OLD) -> Environment:
    return Environment(
        id=uuid.uuid4(),
        name="production",
        project_id=project_id,
        mode=EnvironmentMode.PRODUCTION,
        container_id=container_id,
    )


@dataclass
class Server:
    project: Project
    environment: Environment
    env_dir: Path
    saved: list[tuple[uuid.UUID, str]]
    projects_dir: Path

    def service(self, docker: MountingDocker) -> EnvironmentService:
        return EnvironmentService(
            docker,
            pgdog=PgDogConfig(docker, self.projects_dir / "pgdog"),
            pg=PostgresProvisioning(docker),
            projects_dir=self.projects_dir,
        )


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Server:
    """A server with one project and one environment, its database answered in memory."""
    project = a_project()
    environment = an_environment(project.id)
    saved: list[tuple[uuid.UUID, str]] = []

    async def list_all() -> list[Environment]:
        return [environment]

    async def get_by_id(project_id: uuid.UUID) -> Project:
        return project

    async def get_or_default() -> ProxyConfig:
        return ProxyConfig()

    async def update_container_id(environment_id: uuid.UUID, container_id: str) -> None:
        saved.append((environment_id, container_id))

    monkeypatch.setattr(service_module.EnvironmentRepository, "list_all", staticmethod(list_all))
    monkeypatch.setattr(service_module.EnvironmentRepository, "update_container_id", staticmethod(update_container_id))
    monkeypatch.setattr(service_module.ProjectRepository, "get_by_id", staticmethod(get_by_id))
    monkeypatch.setattr(service_module.ProxyConfigRepository, "get_or_default", staticmethod(get_or_default))

    env_dir = tmp_path / project.name / environment.name
    (env_dir / "addons" / "sales").mkdir(parents=True)
    (env_dir / "addons" / "sales" / "__manifest__.py").write_text("{}")
    return Server(project=project, environment=environment, env_dir=env_dir, saved=saved, projects_dir=tmp_path)


async def test_the_container_missing_the_mount_is_remade(server: Server) -> None:
    docker = MountingDocker({OLD: {"/var/lib/odoo"}})

    remounted = await server.service(docker).remount_addons()

    assert [(line.environment, line.outcome) for line in remounted] == [("production", "rebuilt")]
    assert docker.stopped == [OLD]
    assert docker.created == 1
    assert docker.started == ["container-new-1"]
    assert server.saved == [(server.environment.id, "container-new-1")]


async def test_the_data_volume_stays(server: Server) -> None:
    """The one thing that cannot be remade is the environment's database."""
    docker = MountingDocker({OLD: {"/var/lib/odoo"}})

    await server.service(docker).remount_addons()

    assert docker.removed == [(OLD, False)]


async def test_one_already_mounted_is_left_alone(server: Server) -> None:
    docker = MountingDocker({OLD: {"/var/lib/odoo", ODOO_ADDONS_DIR}})

    assert [line.outcome for line in await server.service(docker).remount_addons()] == ["already mounted"]
    assert docker.stopped == []
    assert docker.created == 0


async def test_one_that_only_mounted_the_repository_is_remade(server: Server) -> None:
    """The earlier layout: one tree, the customer's, hung from extra-addons."""
    docker = MountingDocker({OLD: {"/var/lib/odoo", EXTRA_ADDONS}})

    assert [line.outcome for line in await server.service(docker).remount_addons()] == ["rebuilt"]


async def test_a_project_without_a_repository_needs_no_mounts(server: Server) -> None:
    server.project.has_repository = False
    docker = MountingDocker({OLD: {"/var/lib/odoo"}})

    assert [line.outcome for line in await server.service(docker).remount_addons()] == ["already mounted"]


async def test_a_stopped_environment_stays_stopped(server: Server) -> None:
    docker = MountingDocker({OLD: {"/var/lib/odoo"}}, state=ContainerState.EXITED)

    await server.service(docker).remount_addons()

    assert docker.created == 1
    assert docker.started == []


async def test_the_addons_path_points_at_what_is_on_disk(server: Server) -> None:
    """The old conf names paths that no longer exist; the new one names those that do."""
    conf = server.env_dir / "config" / "odoo.conf"
    conf.parent.mkdir(parents=True, exist_ok=True)
    conf.write_text("[options]\naddons_path = /mnt/old-addons\n")

    await server.service(MountingDocker({OLD: {"/var/lib/odoo"}})).remount_addons()

    assert OdooConf.read_project_paths(conf) == [ODOO_ADDONS_DIR]


async def test_a_container_remade_from_outside_is_found_by_its_name(server: Server) -> None:
    """The row kept an id that no longer exists, which is how an environment ends up
    looking as if it had no container."""
    name = f"odoo_{server.environment.id.hex}"
    docker = MountingDocker({name: {"/var/lib/odoo", EXTRA_ADDONS}})

    report = await server.service(docker).remount_addons()

    assert [line.outcome for line in report] == ["rebuilt"]
    assert docker.stopped == [name]


async def test_an_environment_without_a_container_says_so(server: Server) -> None:
    report = await server.service(MountingDocker({})).remount_addons()

    assert [line.outcome for line in report] == ["no container"]
