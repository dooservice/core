"""PgDog lifecycle service and runtime config manager."""

from __future__ import annotations

from pathlib import Path

from docker.errors import NotFound
from tomlkit import aot, document, dumps, parse, table

from dooservice_docker import DockerClient
from dooservice_models import (
    DOOSERVICE_NETWORK_NAME,
    PGDOG_CONFIG_DIR,
    PGDOG_CONTAINER_NAME,
    PGDOG_DEFAULT_POOL_SIZE,
    PGDOG_IMAGE,
    PGDOG_PORT,
    POSTGRES_CONTAINER_NAME,
    POSTGRES_PORT,
    ContainerSpec,
    ContainerState,
    Healthcheck,
    RestartPolicy,
)

from ..config import PgDogSettings
from ..platform.pins import ImagePins
from .service_status import ServiceStatus


class PgDogService:
    def __init__(
        self,
        docker: DockerClient,
        config_dir: Path,
        settings: PgDogSettings,
        network_name: str = DOOSERVICE_NETWORK_NAME,
        pins: ImagePins | None = None,
    ) -> None:
        self.docker = docker
        self.config_dir = config_dir
        self.settings = settings
        self.network_name = network_name
        self.pins = pins or ImagePins()

    def build_spec(self) -> ContainerSpec:
        return ContainerSpec(
            image=self.pins.infrastructure("pgdog", PGDOG_IMAGE),
            name=PGDOG_CONTAINER_NAME,
            volumes={str(self.config_dir): PGDOG_CONFIG_DIR},
            network=self.network_name,
            working_dir=PGDOG_CONFIG_DIR,
            healthcheck=Healthcheck(
                # Bash opening the port, not netcat: the pgdog image does not carry
                # netcat, so that check failed every time and left a pooler that works
                # marked unhealthy for as long as it ran.
                test=["CMD-SHELL", f"timeout 1 bash -c '</dev/tcp/127.0.0.1/{PGDOG_PORT}'"],
                interval_seconds=2,
                timeout_seconds=2,
                retries=15,
                start_period_seconds=3,
            ),
            restart_policy=RestartPolicy.UNLESS_STOPPED,
        )

    def write_initial_config(self) -> None:
        self.config_dir.mkdir(parents=True, exist_ok=True)
        pgdog_toml = self.config_dir / "pgdog.toml"
        users_toml = self.config_dir / "users.toml"
        if not pgdog_toml.exists():
            pg = self.settings
            pgdog_toml.write_text(
                f"[general]\n"
                f'host = "0.0.0.0"\n'
                f"port = {PGDOG_PORT}\n"
                f"workers = {pg.workers}\n"
                f'pooler_mode = "{pg.pooler_mode}"\n'
                f"default_pool_size = {pg.default_pool_size}\n"
                f"min_pool_size = {pg.min_pool_size}\n"
                f'auth_type = "md5"\n'
                f"connect_timeout = {pg.connect_timeout}\n"
                f"checkout_timeout = {pg.checkout_timeout}\n"
                f"idle_timeout = {pg.idle_timeout}\n"
                f"server_lifetime = {pg.server_lifetime}\n"
            )
        if not users_toml.exists():
            users_toml.write_text("")

    async def ensure_running(self) -> None:
        await self.docker.ensure_network(self.network_name)
        self.write_initial_config()
        try:
            info = await self.docker.inspect_container(PGDOG_CONTAINER_NAME)
        except NotFound:
            spec = self.build_spec()
            await self.docker.ensure_image(spec.image)
            container_id = await self.docker.create_container(spec)
            await self.docker.start_container(container_id)
            return
        if info.state != ContainerState.RUNNING:
            await self.docker.start_container(PGDOG_CONTAINER_NAME)

    async def stop(self) -> None:
        await self.docker.stop_container(PGDOG_CONTAINER_NAME)

    async def destroy(self) -> None:
        await self.docker.remove_container(PGDOG_CONTAINER_NAME, force=True)

    async def status(self) -> ServiceStatus:
        try:
            info = await self.docker.inspect_container(PGDOG_CONTAINER_NAME)
        except NotFound:
            return ServiceStatus(name="pgdog", running=False)
        return ServiceStatus(name="pgdog", running=info.state == ContainerState.RUNNING, container_id=info.id)


class PgDogConfig:
    def __init__(
        self,
        docker: DockerClient,
        config_dir: Path,
        backend_host: str = POSTGRES_CONTAINER_NAME,
        backend_port: int = POSTGRES_PORT,
        default_pool_size: int = PGDOG_DEFAULT_POOL_SIZE,
        maintenance_pool_size: int = 20,
    ) -> None:
        self.docker = docker
        self.config_dir = config_dir
        self.backend_host = backend_host
        self.backend_port = backend_port
        self.default_pool_size = default_pool_size
        self.maintenance_pool_size = maintenance_pool_size
        self.pgdog_toml = config_dir / "pgdog.toml"
        self.users_toml = config_dir / "users.toml"

    @staticmethod
    def load(path: Path):
        return parse(path.read_text()) if path.exists() else document()

    @staticmethod
    def save(path: Path, data) -> None:
        path.write_text(dumps(data))

    def pool_size_for_workers(self, workers: int) -> int:
        """How many connections one environment may hold against its own database.

        Counted per process rather than guessed: an HTTP worker serves one request at a
        time and uses one or two, the cron worker holds its listen plus the job it runs,
        the websocket process opens its own and the master a stray one. Two per worker on
        a floor of ten, and the floor is what leaves an environment with no workers —one
        that serves in threads— with something to work with.

        Eight per worker was the old number, and with twenty-three environments it asked
        for four times the connections the server has: a pool that does not fit shares
        nothing out, it only moves the failure to whoever arrives first.
        """
        return max(self.default_pool_size, workers * 2 + 10)

    def set_user_pool_size(self, users_doc, user: str, db_name: str, pool_size: int) -> None:
        for entry in self.aot(users_doc, "users"):
            if entry.get("name") == user and entry.get("database") == db_name:
                entry["pool_size"] = pool_size
                return

    async def add_database(self, database: str, user: str, password: str, workers: int = 1) -> None:
        tenant_pool = self.pool_size_for_workers(workers)

        config = self.load(self.pgdog_toml)
        databases = self.aot(config, "databases")
        existing_db_names = {item.get("name") for item in databases}
        for db_name in (database, "postgres"):
            if db_name in existing_db_names:
                continue
            entry = table()
            entry["name"] = db_name
            entry["host"] = self.backend_host
            entry["port"] = self.backend_port
            databases.append(entry)
        users = self.load(self.users_toml)
        user_entries = self.aot(users, "users")
        existing_user_keys = {(item.get("name"), item.get("database")) for item in user_entries}
        for db_name in (database, "postgres"):
            pool = tenant_pool if db_name == database else self.maintenance_pool_size
            if (user, db_name) in existing_user_keys:
                self.set_user_pool_size(users, user, db_name, pool)
                continue
            entry = table()
            entry["name"] = user
            entry["database"] = db_name
            entry["password"] = password
            entry["pool_size"] = pool
            user_entries.append(entry)
        self.save(self.users_toml, users)
        self.save(self.pgdog_toml, config)
        await self.reload()

    def database_names(self) -> list[str]:
        return [str(item.get("name", "")) for item in self.aot(self.load(self.pgdog_toml), "databases")]

    async def remove_database(self, database: str, user: str) -> None:
        config = self.load(self.pgdog_toml)
        kept_dbs = [item for item in self.aot(config, "databases") if item.get("name") != database]
        databases = aot()
        for item in kept_dbs:
            databases.append(item)
        config["databases"] = databases

        users = self.load(self.users_toml)
        kept_users = [
            item
            for item in self.aot(users, "users")
            if item.get("database") != database
            and not (item.get("name") == user and item.get("database") == "postgres")
        ]
        user_entries = aot()
        for item in kept_users:
            user_entries.append(item)
        users["users"] = user_entries
        self.save(self.users_toml, users)
        self.save(self.pgdog_toml, config)
        await self.reload()

    async def add_user(self, database: str, user: str, password: str, pool_size: int) -> None:
        """One more user of a database PgDog already serves, such as a console's own."""
        users = self.load(self.users_toml)
        entry = table()
        entry["name"] = user
        entry["database"] = database
        entry["password"] = password
        entry["pool_size"] = pool_size
        self.aot(users, "users").append(entry)
        self.save(self.users_toml, users)
        await self.reload()

    async def remove_user(self, database: str, user: str) -> None:
        users = self.load(self.users_toml)
        kept = aot()
        for item in self.aot(users, "users"):
            if not (item.get("name") == user and item.get("database") == database):
                kept.append(item)
        users["users"] = kept
        self.save(self.users_toml, users)
        await self.reload()

    async def update_pool_size(self, database: str, user: str, workers: int) -> None:
        """Recalculate and apply pool_size after a worker count change."""
        tenant_pool = self.pool_size_for_workers(workers)
        users = self.load(self.users_toml)
        self.set_user_pool_size(users, user, database, tenant_pool)
        self.set_user_pool_size(users, user, "postgres", self.maintenance_pool_size)
        self.save(self.users_toml, users)
        await self.reload()

    @staticmethod
    def aot(doc, key: str):
        if key not in doc:
            doc[key] = aot()
        return doc[key]

    async def reload(self) -> None:
        """Tells a running pooler to read its files again; a stopped one reads them when it starts."""
        if await self.docker.container_running(PGDOG_CONTAINER_NAME):
            await self.docker.run_command(PGDOG_CONTAINER_NAME, ["kill", "-HUP", "1"])
