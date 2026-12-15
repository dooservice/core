from __future__ import annotations

from collections import Counter
from collections.abc import Awaitable, Callable
import logging
from pathlib import Path
import shutil
import uuid
from uuid import UUID

from dooservice_git.checkout import Layout
import httpx
import msgspec

from dooservice_db_agent import EnvironmentRepository, ProjectRepository, ProxyConfigRepository
from dooservice_docker import DockerClient
from dooservice_models import (
    CONTAINER_STOP_TIMEOUT_SECONDS,
    ODOO_ADDONS_DIR,
    ODOO_ADDONS_MOUNT,
    ODOO_BACKUPS_DIR,
    ODOO_DATA_DIR,
    SSL_READINESS_POLL_INTERVAL_SECONDS,
    SSL_READINESS_TIMEOUT_SECONDS,
    ContainerState,
    Environment,
    EnvironmentConfig,
    EnvironmentMode,
    EnvironmentState,
    Project,
    ProxyConfig,
)
from dooservice_models.constants import PLATFORM_MIN_FREE_DISK_GB
from dooservice_sdk.environments.modules import ModuleScan
from dooservice_sdk.environments.odoo import OdooContainer
from dooservice_sdk.environments.odoo_conf import OdooConf

from ..bootstrap.pgdog import PgDogConfig
from ..bootstrap.postgres import PostgresProvisioning
from ..errors import CloneFailedError, DatabaseInitializationFailedError, NeutralizeFailedError, NotEnoughDiskError
from ..platform.constants import BYTES_PER_GB
from ..platform.pins import ImagePins
from ..polling import Polling
from ..status.routing import StatusRouting
from . import odoo
from .admin_password import AdminPassword
from .removal import EnvironmentRemoval
from .removal_steps import RemovalSteps
from .tenant_network import TenantNetworks

log = logging.getLogger(__name__)


class Remount(msgspec.Struct):
    """What was done to an environment's container when its mounts were checked."""

    environment: str
    outcome: str
    detail: str = ""

    @staticmethod
    def tally(report: list[Remount]) -> str:
        counted = Counter(line.outcome for line in report)
        return ", ".join(f"{count} {outcome}" for outcome, count in sorted(counted.items())) or "nothing to check"


class EnvironmentService:
    def __init__(
        self,
        docker: DockerClient,
        pgdog: PgDogConfig,
        pg: PostgresProvisioning,
        projects_dir: Path,
        pins: ImagePins | None = None,
        proxy_files_dir: Path | None = None,
    ) -> None:
        self.docker = docker
        self.pgdog = pgdog
        self.pg = pg
        self.projects_dir = projects_dir
        self.layout = Layout(projects_dir)
        self.pins = pins or ImagePins()
        self.proxy_files_dir = proxy_files_dir
        self.networks = TenantNetworks(docker)

    @staticmethod
    def build_environment(
        project: Project,
        mode: EnvironmentMode,
        *,
        environment_id: uuid.UUID | None = None,
        odoo_version: str | None = None,
        admin_email: str = "",
        admin_password: str = "",
        timezone: str | None = None,
        language: str | None = None,
        has_repository: bool = False,
        base_workers: int = 1,
    ) -> Environment:
        env_id = environment_id or uuid.uuid4()
        short = env_id.hex[:8]
        name = f"{project.name}-{mode.value}-{env_id.hex[:4]}"
        if mode == EnvironmentMode.PRODUCTION:
            name = project.name

        config_kwargs: dict = {
            "pg_db_name": f"db_{short}",
            "pg_db_user": f"usr_{short}",
            "pg_db_password": uuid.uuid4().hex,
            "admin_email": admin_email,
            "admin_password": AdminPassword.given_or_random(admin_password),
            "base_workers": base_workers,
        }
        if timezone:
            config_kwargs["timezone"] = timezone
        if language:
            config_kwargs["language"] = language

        return Environment(
            id=env_id,
            project_id=project.id,
            name=name,
            mode=mode,
            odoo_version=odoo_version or project.odoo_version,
            has_repository=has_repository,
            config=EnvironmentConfig(**config_kwargs),
        )

    async def configure_dns(
        self, environment: Environment, primary_domain: str = ""
    ) -> tuple[Environment, ProxyConfig]:
        """Record which hostname this environment answers on.

        The record behind it already exists: the orchestrator created it before
        dispatching this job, which is what lets Traefik pass an HTTP-01 challenge
        on the first attempt. `primary_domain` is that same hostname, sent down
        rather than derived here so the two sides cannot disagree about it.
        """
        proxy = await ProxyConfigRepository.get_or_default()
        environment.config.primary_domain = primary_domain or proxy.primary_domain_for(environment.name)
        environment.config.proxy_network_name = proxy.network_name
        return environment, proxy

    async def provision_postgres(self, environment: Environment) -> None:
        await self.pg.provision_environment(
            environment.config.pg_db_user,
            environment.config.pg_db_password,
        )

    async def configure_pooler(self, environment: Environment) -> None:
        total_workers = environment.config.base_workers + environment.config.extra_workers
        await self.pgdog.add_database(
            environment.config.pg_db_name,
            environment.config.pg_db_user,
            environment.config.pg_db_password,
            workers=total_workers,
        )

    async def update_pooler_workers(self, environment: Environment) -> None:
        total_workers = environment.config.base_workers + environment.config.extra_workers
        await self.pgdog.update_pool_size(
            environment.config.pg_db_name,
            environment.config.pg_db_user,
            total_workers,
        )

    async def make_room_for(self, image: str) -> None:
        """An Odoo image not here yet is several GB: a new environment is refused before it
        fills the disk Postgres writes on, not half way through the download."""
        if await self.docker.image_id(image):
            return
        here = self.projects_dir if self.projects_dir.exists() else self.projects_dir.parent
        free_gb = shutil.disk_usage(here).free / BYTES_PER_GB
        if free_gb < PLATFORM_MIN_FREE_DISK_GB:
            raise NotEnoughDiskError(free_gb, PLATFORM_MIN_FREE_DISK_GB)

    async def initialize_database(self, environment: Environment, proxy_config: ProxyConfig) -> None:
        spec = OdooContainer.build_spec(
            environment,
            tls_enabled=proxy_config.tls.enabled,
            image=self.pins.odoo(environment.odoo_version),
        )
        await self.make_room_for(spec.image)
        await self.networks.ensure(environment)
        init_result = await self.docker.run_ephemeral(
            image=spec.image,
            command=OdooContainer.build_db_init_command(environment),
            network=spec.network,
            volumes=spec.volumes,
        )
        if init_result.exit_code != 0:
            raise DatabaseInitializationFailedError(init_result.exit_code, init_result.output.strip())
        await self.pg.isolate(environment.config.pg_db_name, environment.config.pg_db_user)

    async def create_container(
        self,
        environment: Environment,
        proxy_config: ProxyConfig,
        image: str = "",
        network: str = "",
    ) -> Environment:
        """On its own network, or on `network` when going back to the one it had. On the Odoo
        image the platform pins, or on `image` when one is given: the one an
        environment ran before, when it did not come up on the new one."""
        addons_dir: Path | None = None
        config_dir: Path | None = None
        try:
            project = await ProjectRepository.get_by_id(environment.project_id)
            if project.has_repository:
                addons_dir = self.layout.addons_dir(project.name, environment.name)
                addons_dir.mkdir(parents=True, exist_ok=True)
            self.write_conf(environment, project.name)
            config_dir = self.layout.config_dir(project.name, environment.name)
        except Exception:
            log.warning("Could not write odoo.conf for env %s", environment.id, exc_info=True)
            config_dir = None
            addons_dir = None

        spec = OdooContainer.build_spec(
            environment,
            tls_enabled=proxy_config.tls.enabled,
            certificates_from_file=proxy_config.tls.from_file,
            addons_dir=addons_dir,
            config_dir=config_dir,
            image=image or self.pins.odoo(environment.odoo_version),
            failure_page=self.proxy_files_dir is not None and StatusRouting.written(self.proxy_files_dir),
            network=network,
        )
        if not network:
            await self.networks.ensure(environment)
        environment.container_id = await self.docker.create_container(spec)
        return environment

    def write_conf(self, environment: Environment, project_name: str) -> list[str]:
        """Its odoo.conf as this agent writes it. Says the addons paths it names."""
        addons_paths = ModuleScan.scan_environment(self.layout.env_dir(project_name, environment.name))
        OdooConf.write(
            self.layout.conf_path(project_name, environment.name),
            environment,
            addons_paths,
            self.pgdog.default_pool_size,
        )
        return addons_paths

    async def start_container(self, environment: Environment) -> None:
        await self.docker.start_container(environment.container())

    async def remount_addons(self) -> list[Remount]:
        """Give the containers that lack the project's repository the mount they need.

        A container keeps the mounts it was born with, so one created before the project's
        repository was mounted at `/mnt/addons` never sees it, however well the platform
        writes it. Recreating the container is the only way to change
        that, and it is all this does: nothing on disk is touched, and the data volume is
        named, so it outlives the container that mounted it.

        Every environment comes back with what was done to it. Silence was worse than
        useless the first time this ran: "nothing needed doing" and "nothing could be
        looked at" read identically in an empty log.
        """
        report: list[Remount] = []
        proxy_config = await ProxyConfigRepository.get_or_default()
        for environment in await EnvironmentRepository.list_all():
            report.append(await self.remount_one(environment, proxy_config))
        log.info("Addon mounts: %s", Remount.tally(report))
        return report

    async def remount_one(self, environment: Environment, proxy_config: ProxyConfig) -> Remount:
        container = await self.live_container(environment)
        if not container:
            return Remount(environment.name, "no container")
        missing = await self.missing_mounts(environment, await self.docker.mounts_of(container))
        if not missing:
            return Remount(environment.name, "already mounted")
        try:
            await self.remount(environment, container, proxy_config)
        except Exception as error:
            log.warning("Could not remount the addons of env %s", environment.id, exc_info=True)
            return Remount(environment.name, "failed", str(error))
        return Remount(environment.name, "rebuilt", " ".join(sorted(missing)))

    async def live_container(self, environment: Environment) -> str:
        """This environment's container, by the id on file or by its name.

        The id changes every time the container is rebuilt and the row can be left
        holding one that no longer exists — which is how an environment ends up looking
        like it has no container at all. The name never changes.
        """
        if environment.container_id and await self.docker.container_present(environment.container_id):
            return environment.container_id
        name = OdooContainer.container_name(environment)
        return name if await self.docker.container_present(name) else ""

    async def missing_mounts(self, environment: Environment, mounts: set[str]) -> set[str]:
        """Whether the project's repository is mounted, when the project has one.

        Named as it is inside the container, without the `:ro` the mount carries, which is
        how Docker reports it back.
        """
        wanted: set[str] = set()
        try:
            project = await ProjectRepository.get_by_id(environment.project_id)
        except Exception:
            log.warning("Could not resolve the project of env %s", environment.id, exc_info=True)
            return set()
        if project.has_repository:
            wanted.add(ODOO_ADDONS_DIR)
        return wanted - mounts

    async def remount(self, environment: Environment, container: str, proxy_config: ProxyConfig) -> None:
        await self.recreate_container(
            environment, container, start=await self.is_running(container), proxy=proxy_config
        )

    async def recreate_container(
        self,
        environment: Environment,
        container: str,
        *,
        start: bool,
        image: str = "",
        network: str = "",
        proxy: ProxyConfig | None = None,
    ) -> Environment:
        """Its container made again, on the pinned image or on `image`. Its data is in a named
        volume and outlives the container; nothing else is touched."""
        await self.docker.stop_container(container, timeout=CONTAINER_STOP_TIMEOUT_SECONDS)
        await self.docker.remove_container(container, volumes=False)
        proxy = proxy or await ProxyConfigRepository.get_or_default()
        environment = await self.create_container(environment, proxy, image, network)
        await EnvironmentRepository.update_container_id(environment.id, environment.container())
        if start:
            await self.start_container(environment)
        return environment

    async def is_running(self, container: str) -> bool:
        """Whether to start the replacement: a stopped environment stays stopped."""
        try:
            return (await self.docker.inspect_container(container)).state is ContainerState.RUNNING
        except Exception:
            return False

    async def wait_for_ssl(self, environment: Environment, proxy_config: ProxyConfig) -> None:
        """Wait for the instance to answer over HTTPS.

        Skipped on a private network: the name resolves inside the customer's own DNS
        and this server is not it, so waiting here would only ever time out.
        """
        if proxy_config.tls.from_file:
            return
        if not proxy_config.tls.enabled or not environment.config.primary_domain:
            return
        domain = environment.config.primary_domain
        ready = await Polling.until(
            lambda: self.health_check_passes(domain), SSL_READINESS_TIMEOUT_SECONDS, SSL_READINESS_POLL_INTERVAL_SECONDS
        )
        if not ready:
            log.warning("Instance at %s not ready after %ds; continuing", domain, SSL_READINESS_TIMEOUT_SECONDS)

    @staticmethod
    async def health_check_passes(domain: str) -> bool:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(f"https://{domain}/web/health")
                return response.json().get("status") == "pass"
        except Exception:
            return False

    async def save_environment(self, environment: Environment) -> Environment:
        environment.start()
        await EnvironmentRepository.save(environment)
        return environment

    async def prepare_clone(
        self,
        source_id: UUID,
        mode: EnvironmentMode,
        *,
        environment_id: UUID | None = None,
        base_workers: int = 0,
    ) -> tuple[Environment, Environment]:
        source = await EnvironmentRepository.get(source_id)
        project = await ProjectRepository.get_by_id(source.project_id)
        target = self.build_environment(
            project,
            mode,
            environment_id=environment_id,
            has_repository=project.has_repository,
            base_workers=base_workers,
        )
        return target, source

    async def load_environment_data(
        self,
        target: Environment,
        temp_dir: Path,
        temp_filename: str,
        *,
        neutralize: bool = True,
    ) -> None:
        container_path = f"{ODOO_BACKUPS_DIR}/{temp_filename}"
        addons_dir, addons_paths = await self.addons_mount(target)

        volumes: dict[str, str] = {
            OdooContainer.data_volume(target): ODOO_DATA_DIR,
            str(temp_dir): ODOO_BACKUPS_DIR,
        }
        if neutralize and addons_dir is not None:
            volumes[str(addons_dir)] = ODOO_ADDONS_MOUNT

        load_result = await self.docker.run_ephemeral(
            image=self.pins.odoo(target.odoo_version),
            command=OdooContainer.build_load_cmd(
                target, container_path, neutralize=neutralize, addons_paths=addons_paths
            ),
            network=await self.networks.ensure(target),
            volumes=volumes,
        )
        (temp_dir / temp_filename).unlink(missing_ok=True)
        if load_result.exit_code != 0:
            raise CloneFailedError("load", load_result.output.strip())
        await self.pg.isolate(target.config.pg_db_name, target.config.pg_db_user)

    async def addons_mount(self, environment: Environment) -> tuple[Path | None, list[str]]:
        """The tree this environment loads from, and the paths inside it.

        Scanning beats reading `addons_path` back out of `odoo.conf`: it is the same
        function that writes that file in the first place, so it stays right even for an
        environment whose conf was never rewritten after a sync.
        """
        try:
            project = await ProjectRepository.get_by_id(environment.project_id)
        except Exception:
            log.warning("Could not resolve the addons of env %s", environment.id, exc_info=True)
            return None, []
        addons_dir = self.layout.addons_dir(project.name, environment.name)
        if not addons_dir.exists():
            return None, []
        return addons_dir, ModuleScan.scan_environment(self.layout.env_dir(project.name, environment.name))

    async def odoo_volumes(self, environment: Environment) -> tuple[dict[str, str], list[str]]:
        """What a one-shot Odoo container needs to act on this environment as its server would.

        Its data, its config — which carries the database connection — and its addons,
        so the models loaded are the ones the running server has. Shared by everything
        that runs Odoo beside an environment rather than inside it.
        """
        project = await ProjectRepository.get_by_id(environment.project_id)
        addons_dir, addons_paths = await self.addons_mount(environment)
        volumes: dict[str, str] = {
            OdooContainer.data_volume(environment): ODOO_DATA_DIR,
            str(self.layout.config_dir(project.name, environment.name)): odoo.ODOO_CONFIG_MOUNT,
        }
        if addons_dir is not None:
            volumes[str(addons_dir)] = ODOO_ADDONS_MOUNT
        return volumes, addons_paths

    async def neutralize_database(self, environment: Environment) -> None:
        volumes, addons_paths = await self.odoo_volumes(environment)

        result = await self.docker.run_ephemeral(
            image=self.pins.odoo(environment.odoo_version),
            command=OdooContainer.build_db_neutralize_cmd(environment, addons_paths),
            network=await self.networks.ensure(environment),
            volumes=volumes,
        )
        if result.exit_code != 0:
            raise NeutralizeFailedError("neutralize", result.output.strip())

    async def start(self, environment_id: UUID) -> Environment:
        env = await self.get(environment_id)
        await self.docker.start_container(env.container())
        env.start()
        await EnvironmentRepository.update_runtime_state(env.id, env.runtime_state)
        return env

    async def stop(self, environment_id: UUID) -> Environment:
        env = await self.get(environment_id)
        await self.docker.stop_container(env.container(), timeout=CONTAINER_STOP_TIMEOUT_SECONDS)
        env.stop()
        await EnvironmentRepository.update_runtime_state(env.id, env.runtime_state)
        return env

    async def restart(self, environment_id: UUID) -> Environment:
        env = await self.get(environment_id)
        await self.docker.restart_container(env.container(), timeout=CONTAINER_STOP_TIMEOUT_SECONDS)
        env.start()
        await EnvironmentRepository.update_runtime_state(env.id, env.runtime_state)
        return env

    async def deprovision_postgres(self, environment: Environment) -> None:
        await self.pg.deprovision_environment(environment.config.pg_db_name, environment.config.pg_db_user)

    async def remove_pooler(self, environment: Environment) -> None:
        await self.pgdog.remove_database(environment.config.pg_db_name, environment.config.pg_db_user)

    async def update_routing(self, environment_id: UUID) -> Environment:
        environment = await EnvironmentRepository.get(environment_id)
        await EnvironmentRepository.update_runtime_state(environment_id, EnvironmentState.PROVISIONING)
        try:
            environment = await self.recreate_container(environment, environment.container(), start=True)
            await EnvironmentRepository.update_runtime_state(environment_id, EnvironmentState.RUNNING)
            return environment
        except Exception:
            await EnvironmentRepository.update_runtime_state(environment_id, EnvironmentState.FAILED)
            raise

    async def take_down(
        self, environment: Environment, step: Callable[[str, Awaitable[object]], Awaitable[None]]
    ) -> None:
        """Its container, data volume, pooler entry, database and roles, each `step` run whatever came before."""
        container = environment.container_id or OdooContainer.container_name(environment)
        await step("remove its container", self.docker.remove_container(container, force=True))
        await step("remove its data volume", self.docker.remove_volume(OdooContainer.data_volume(environment)))
        await step("take it off the pooler", self.remove_pooler(environment))
        await step("drop its database and roles", self.deprovision_postgres(environment))

    async def get(self, environment_id: UUID) -> Environment:
        return await EnvironmentRepository.get(environment_id)

    async def list(self, project_name: str) -> list[Environment]:
        project = await ProjectRepository.get_by_name(project_name)
        return await EnvironmentRepository.list_for_project(project.id)

    async def delete(self, environment_id: UUID, steps: RemovalSteps) -> None:
        """Every part of the environment that can go goes; `steps` keeps what could not.

        The DNS records are the orchestrator's to remove: it owns the zone credentials.
        """
        await EnvironmentRemoval(self, await self.get(environment_id), steps).remove()
