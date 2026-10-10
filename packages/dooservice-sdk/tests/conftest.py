"""One Odoo 19, installed once, for every test that needs a real database.

Starting Postgres and installing Odoo costs more than the tests that use it, so it is done
once for the whole session and handed to whoever asks. Nothing in here runs unless the
docker marker is selected.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import suppress
import os
from pathlib import Path
import tempfile
import uuid

import pytest_asyncio

from dooservice_db_agent.db import close_db, init_db
from dooservice_docker import DockerClient
from dooservice_sdk.bridge import BridgeMode, BridgeSpec

ODOO_IMAGE = "odoo:19"
POSTGRES_IMAGE = "postgres:17-alpine"
DATABASE = "bridgetest"
DB_USER = "odoo"
DB_PASSWORD = "odoo"  # noqa: S105
INSTALL_TIMEOUT_SECONDS = 900

CONFIG = """[options]
db_host = {host}
db_port = 5432
db_user = {user}
db_password = {password}
db_name = {database}
dbfilter = ^{database}$
list_db = False
data_dir = /var/lib/odoo
"""


class Odoo19:
    """One Postgres, one database with `base` installed, and the paths a bridge needs."""

    def __init__(self) -> None:
        self.tag = uuid.uuid4().hex[:8]
        self.network = f"bridge-test-{self.tag}"
        self.postgres = f"bridge-pg-{self.tag}"
        self.config_dir = Path(tempfile.mkdtemp(prefix="bridge-conf-"))
        self.docker = DockerClient()

    async def start(self) -> None:
        await self.docker.create_network(self.network, labels={})
        await self.docker.pull_image(POSTGRES_IMAGE)
        client = self.docker.docker
        client.containers.run(
            POSTGRES_IMAGE,
            name=self.postgres,
            detach=True,
            network=self.network,
            environment={"POSTGRES_USER": DB_USER, "POSTGRES_PASSWORD": DB_PASSWORD, "POSTGRES_DB": "postgres"},
        )
        await self.wait_for_postgres()
        self.write_config()
        await self.install_base()

    async def wait_for_postgres(self) -> None:
        for _ in range(60):
            result = await self.docker.run_command(self.postgres, ["pg_isready", "-U", DB_USER])
            if result.exit_code == 0:
                return
            await asyncio.sleep(1)
        raise RuntimeError("postgres never became ready")

    def write_config(self) -> None:
        conf = self.config_dir / "odoo.conf"
        conf.write_text(
            CONFIG.format(host=self.postgres, user=DB_USER, password=DB_PASSWORD, database=DATABASE)
        )
        os.chmod(self.config_dir, 0o755)  # noqa: S103
        os.chmod(conf, 0o644)

    async def install_base(self) -> None:
        result = await self.docker.run_ephemeral(
            ODOO_IMAGE,
            [
                "odoo",
                "-c",
                "/etc/odoo/odoo.conf",
                "-d",
                DATABASE,
                "-i",
                "base,account",
                "--without-demo=all",
                "--stop-after-init",
                "--log-level=warn",
            ],
            network=self.network,
            volumes={str(self.config_dir): "/etc/odoo:ro"},
        )
        if result.exit_code != 0:
            raise RuntimeError(f"installing base failed: {result.output[-2000:]}")

    def spec(self, mode: BridgeMode) -> BridgeSpec:
        """A bridge onto this database, in the mode the test needs."""
        return BridgeSpec(
            image=ODOO_IMAGE,
            database=DATABASE,
            config_dir=str(self.config_dir),
            config_file="/etc/odoo/odoo.conf",
            mode=mode,
            network=self.network,
            owner=f"test-{self.tag}",
        )

    async def stop(self) -> None:
        for name in (self.postgres,):
            with suppress(Exception):
                await self.docker.stop_container(name)
                await self.docker.remove_container(name, force=True)
        with suppress(Exception):
            await self.docker.remove_network(self.network)



@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def odoo() -> AsyncIterator[Odoo19]:
    instance = Odoo19()
    await instance.start()
    yield instance
    await instance.stop()


@pytest_asyncio.fixture
async def db() -> AsyncIterator[None]:
    """The agent's own database, in memory and migrated, for tests that read and write backups."""
    await init_db("sqlite://:memory:")
    yield
    await close_db()
