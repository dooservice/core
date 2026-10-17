from __future__ import annotations

import asyncio
from collections import Counter
import logging
from pathlib import Path
import shutil
import uuid
from uuid import UUID

import httpx
import msgspec

from dooservice_db_agent import EnvironmentRepository, ProjectRepository, ProxyConfigRepository
from dooservice_docker import DockerClient
from dooservice_models import (
    CONTAINER_STOP_TIMEOUT_SECONDS,
    DOOSERVICE_NETWORK_NAME,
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
    Project,
    ProxyConfig,
    RuntimeState,
)
from dooservice_models.constants import CASE_READ_ONLY_ROLE_PREFIX, PLATFORM_MIN_FREE_DISK_GB
from dooservice_sdk.environments.modules import ModuleScan
from dooservice_sdk.environments.odoo import OdooContainer
from dooservice_sdk.environments.odoo_conf import OdooConf

from ..bootstrap.pgdog import PgDogConfig
from ..bootstrap.postgres import PostgresProvisioning
from ..console.history import ConversationHistory
from ..errors import CloneFailedError, DatabaseInitializationFailedError, NeutralizeFailedError, NotEnoughDiskError
from ..paths import SafePaths
from ..platform.constants import BYTES_PER_GB
from ..platform.pins import ImagePins
from ..status.routing import StatusRouting
from . import odoo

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
        projects_dir: Path | None = None,
        pins: ImagePins | None = None,
        proxy_files_dir: Path | None = None,
    ) -> None:
        self.docker = docker
        self.pgdog = pgdog
        self.pg = pg
        self.projects_dir = projects_dir
        self.pins = pins or ImagePins()
        self.proxy_files_dir = proxy_files_dir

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
            "admin_password": admin_password,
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

    async def prepare_environment(
        self,
        project_name: str,
        mode: EnvironmentMode,
        *,
        environment_id: uuid.UUID | None = None,
        odoo_version: str | None = None,
        admin_email: str = "",
        admin_password: str = "",
        timezone: str | None = None,
        language: str | None = None,
        has_repository: bool | None = None,
        base_workers: int = 1,
    ) -> Environment:
        project = await ProjectRepository.get_by_name(project_name)
        return self.build_environment(
            project,
            mode,
            environment_id=environment_id,
            odoo_version=odoo_version,
            admin_email=admin_email,
            admin_password=admin_password,
            timezone=timezone,
            language=language,
            has_repository=has_repository if has_repository is not None else project.has_repository,
            base_workers=base_workers,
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
        if self.projects_dir is None or await self.docker.image_id(image):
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
        init_result = await self.docker.run_ephemeral(
            image=spec.image,
            command=OdooContainer.build_db_init_command(environment),
            network=spec.network,
            volumes=spec.volumes,
        )
        if init_result.exit_code != 0:
            raise DatabaseInitializationFailedError(init_result.exit_code, init_result.output.strip())

    async def create_container(
        self,
        environment: Environment,
        proxy_config: ProxyConfig,
        image: str = "",
    ) -> Environment:
        """On the Odoo image the platform pins, or on `image` when one is given: the one an
        environment ran before, when it did not come up on the new one."""
        addons_dir: Path | None = None
        config_dir: Path | None = None

        if self.projects_dir is not None:
            try:
                project = await ProjectRepository.get_by_id(environment.project_id)
                env_root = self.projects_dir / project.name / environment.name
                config_dir = env_root / "config"
                conf_path = config_dir / "odoo.conf"
                if project.has_repository:
                    addons_dir = env_root / "addons"
                    addons_dir.mkdir(parents=True, exist_ok=True)
                OdooConf.write(conf_path, environment, addons_paths=ModuleScan.scan_environment(env_root))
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
        )
        environment.container_id = await self.docker.create_container(spec)
        return environment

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
        if self.projects_dir is None:
            return []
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
        was_running = await self.is_running(container)
        await self.docker.stop_container(container, timeout=CONTAINER_STOP_TIMEOUT_SECONDS)
        await self.docker.remove_container(container, volumes=False)
        environment = await self.create_container(environment, proxy_config)
        await EnvironmentRepository.update_container_id(environment.id, environment.container())
        if was_running:
            await self.start_container(environment)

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
        deadline = asyncio.get_running_loop().time() + SSL_READINESS_TIMEOUT_SECONDS
        while asyncio.get_running_loop().time() < deadline:
            if await self.health_check_passes(domain):
                return
            await asyncio.sleep(SSL_READINESS_POLL_INTERVAL_SECONDS)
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

    async def dump_environment_data(
        self,
        source: Environment,
        projects_dir: Path,
    ) -> tuple[Path, str]:
        project = await ProjectRepository.get_by_id(source.project_id)
        temp_dir = projects_dir / project.name / source.name / "backups"
        temp_dir.mkdir(parents=True, exist_ok=True)
        temp_filename = f"clone_{uuid.uuid4().hex[:8]}.zip"
        container_path = f"{ODOO_BACKUPS_DIR}/{temp_filename}"
        dump_result = await self.docker.run_ephemeral(
            image=self.pins.odoo(source.odoo_version),
            command=OdooContainer.build_dump_cmd(source, container_path),
            network=DOOSERVICE_NETWORK_NAME,
            volumes={
                f"odoo_data_{source.id.hex}": ODOO_DATA_DIR,
                str(temp_dir): ODOO_BACKUPS_DIR,
            },
        )
        if dump_result.exit_code != 0:
            raise CloneFailedError("dump", dump_result.output.strip())
        return temp_dir, temp_filename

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
            f"odoo_data_{target.id.hex}": ODOO_DATA_DIR,
            str(temp_dir): ODOO_BACKUPS_DIR,
        }
        if neutralize and addons_dir is not None:
            volumes[str(addons_dir)] = ODOO_ADDONS_MOUNT

        load_result = await self.docker.run_ephemeral(
            image=self.pins.odoo(target.odoo_version),
            command=OdooContainer.build_load_cmd(
                target, container_path, neutralize=neutralize, addons_paths=addons_paths
            ),
            network=DOOSERVICE_NETWORK_NAME,
            volumes=volumes,
        )
        (temp_dir / temp_filename).unlink(missing_ok=True)
        if load_result.exit_code != 0:
            raise CloneFailedError("load", load_result.output.strip())

    async def addons_mount(self, environment: Environment) -> tuple[Path | None, list[str]]:
        """The tree this environment loads from, and the paths inside it.

        Scanning beats reading `addons_path` back out of `odoo.conf`: it is the same
        function that writes that file in the first place, so it stays right even for an
        environment whose conf was never rewritten after a sync.
        """
        if self.projects_dir is None:
            return None, []
        try:
            project = await ProjectRepository.get_by_id(environment.project_id)
        except Exception:
            log.warning("Could not resolve the addons of env %s", environment.id, exc_info=True)
            return None, []
        env_dir = self.projects_dir / project.name / environment.name
        addons_dir = env_dir / "addons"
        if not addons_dir.exists():
            return None, []
        return addons_dir, ModuleScan.scan_environment(env_dir)

    async def odoo_volumes(self, environment: Environment) -> tuple[dict[str, str], list[str]]:
        """What a one-shot Odoo container needs to act on this environment as its server would.

        Its data, its config — which carries the database connection — and its addons,
        so the models loaded are the ones the running server has. Shared by everything
        that runs Odoo beside an environment rather than inside it.
        """
        config_dir: str | None = None
        if self.projects_dir is not None:
            project = await ProjectRepository.get_by_id(environment.project_id)
            config_dir = str(self.projects_dir / project.name / environment.name / "config")

        addons_dir, addons_paths = await self.addons_mount(environment)

        volumes: dict[str, str] = {f"odoo_data_{environment.id.hex}": ODOO_DATA_DIR}
        if config_dir is not None:
            volumes[config_dir] = odoo.ODOO_CONFIG_DIR
        if addons_dir is not None:
            volumes[str(addons_dir)] = ODOO_ADDONS_MOUNT
        return volumes, addons_paths

    async def neutralize_database(self, environment: Environment) -> None:
        volumes, addons_paths = await self.odoo_volumes(environment)

        result = await self.docker.run_ephemeral(
            image=self.pins.odoo(environment.odoo_version),
            command=OdooContainer.build_db_neutralize_cmd(environment, addons_paths),
            network=DOOSERVICE_NETWORK_NAME,
            volumes=volumes,
        )
        if result.exit_code != 0:
            raise NeutralizeFailedError("neutralize", result.output.strip())

    async def provision(
        self,
        project_name: str,
        mode: EnvironmentMode,
        *,
        odoo_version: str | None = None,
        admin_email: str = "",
        admin_password: str = "",
        timezone: str | None = None,
        language: str | None = None,
    ) -> Environment:
        env = await self.prepare_environment(
            project_name,
            mode,
            odoo_version=odoo_version,
            admin_email=admin_email,
            admin_password=admin_password,
            timezone=timezone,
            language=language,
        )
        env, proxy = await self.configure_dns(env)
        await self.provision_postgres(env)
        await self.configure_pooler(env)
        await self.initialize_database(env, proxy)
        env = await self.create_container(env, proxy)
        await self.start_container(env)
        return await self.save_environment(env)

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

    async def clone(
        self,
        source_id: UUID,
        *,
        mode: EnvironmentMode = EnvironmentMode.DEVELOPMENT,
        projects_dir: Path,
    ) -> Environment:
        target, source = await self.prepare_clone(source_id, mode)
        target, proxy = await self.configure_dns(target)
        await self.provision_postgres(target)
        await self.configure_pooler(target)
        temp_dir, temp_filename = await self.dump_environment_data(source, projects_dir)
        await self.load_environment_data(target, temp_dir, temp_filename)
        target = await self.create_container(target, proxy)
        await self.start_container(target)
        return await self.save_environment(target)

    @staticmethod
    def former_case_role(owner: str) -> str:
        """The read-only role the AI cases created for an environment, if they ever did.

        Cases are gone, but a role they left behind can still log in and read the
        database, so an environment being removed takes it with it. Dropping a role
        that never existed does nothing.
        """
        return CASE_READ_ONLY_ROLE_PREFIX + owner.split("_", 1)[-1]

    async def deprovision_postgres(self, environment: Environment) -> None:
        await self.pg.deprovision_environment(environment.config.pg_db_name, environment.config.pg_db_user)
        await self.pg.drop_role(self.former_case_role(environment.config.pg_db_user))

    async def remove_pooler(self, environment: Environment) -> None:
        await self.pgdog.remove_database(environment.config.pg_db_name, environment.config.pg_db_user)

    async def update_routing(self, environment_id: UUID) -> Environment:
        environment = await EnvironmentRepository.get(environment_id)
        proxy_config = await ProxyConfigRepository.get_or_default()
        await EnvironmentRepository.update_runtime_state(environment_id, RuntimeState.PROVISIONING)
        try:
            await self.docker.stop_container(environment.container(), timeout=CONTAINER_STOP_TIMEOUT_SECONDS)
            await self.docker.remove_container(environment.container())
            environment = await self.create_container(environment, proxy_config)
            await self.start_container(environment)
            await EnvironmentRepository.update_container_id(environment.id, environment.container())
            await EnvironmentRepository.update_runtime_state(environment_id, RuntimeState.RUNNING)
            return environment
        except Exception:
            await EnvironmentRepository.update_runtime_state(environment_id, RuntimeState.FAILED)
            raise

    async def get(self, environment_id: UUID) -> Environment:
        return await EnvironmentRepository.get(environment_id)

    async def list(self, project_name: str) -> list[Environment]:
        project = await ProjectRepository.get_by_name(project_name)
        return await EnvironmentRepository.list_for_project(project.id)

    async def delete(self, environment_id: UUID) -> None:
        env = await self.get(environment_id)
        # The records are the orchestrator's to remove — it owns the zone credentials.
        if env.container_id:
            await self.docker.remove_container(env.container(), force=True)
        await self.docker.remove_volume(f"odoo_data_{env.id.hex}")
        await self.pgdog.remove_database(env.config.pg_db_name, env.config.pg_db_user)
        await self.pg.deprovision_environment(env.config.pg_db_name, env.config.pg_db_user)
        await self.pg.drop_role(self.former_case_role(env.config.pg_db_user))
        await EnvironmentRepository.delete(env.id)
        if self.projects_dir is not None:
            project = await ProjectRepository.get_by_id(env.project_id)
            env_dir = SafePaths.folder_within(self.projects_dir, project.name, env.name)
            if env_dir.exists():
                shutil.rmtree(env_dir)
            ConversationHistory(self.projects_dir.parent).forget_environment(env.id)
