"""The operator container a console session works in.

One per session, removed with it. It is the environment's own Odoo image plus tools, so
it runs `odoo-bin` against the same database with the same addons — and it is started
with nothing a process inside could escalate with: no capabilities, no new privileges,
a read-only root, its home and /tmp in memory, and limits on memory, CPU and processes.

Without a repository it is a configuration console: the addons directory is mounted
empty and read only, so no module can be put there to install.

It gets a network of its own with pgdog on it and nothing else. The shared network also
carries Postgres with its superuser, the proxy and every other environment's Odoo; none
of that is reachable from here. The internet is, because Claude Code and opencode need it.
"""

from __future__ import annotations

import logging
from pathlib import Path

from dooservice_git.checkout import Layout
import msgspec

from dooservice_docker import DockerClient
from dooservice_models.constants import (
    ODOO_ADDONS_DIR,
    ODOO_DATA_DIR,
    OPERATOR_BUSINESS,
    OPERATOR_CONTROL_DIR,
    OPERATOR_CONTROL_SOCKET,
    OPERATOR_HISTORY,
    OPERATOR_HOME,
    OPERATOR_IMAGE,
    OPERATOR_MEMORY_LIMIT,
    OPERATOR_NANO_CPUS,
    OPERATOR_NO_ADDONS_TMPFS,
    OPERATOR_PIDS_LIMIT,
    OPERATOR_TMPFS,
    OPERATOR_USER,
    PGDOG_CONTAINER_NAME,
)
from dooservice_protocol import ConsoleAiMode

from .constants import LABEL_CONSOLE_ADDONS, LABEL_CONSOLE_ENVIRONMENT, LABEL_CONSOLE_REMOTE, LABEL_CONSOLE_SESSION

log = logging.getLogger(__name__)


class OperatorWorkspace(msgspec.Struct):
    """Everything about an environment an operator needs, and nothing it should not have.

    The database credentials are the environment's own user, never the superuser; the
    config directory is not mounted, because odoo.conf carries the admin password and
    `odoo-bin` gets the connection from the environment instead.
    """

    environment_id: str
    environment_name: str
    project_name: str
    stage: str
    odoo_version: str
    server: str
    branch: str
    build_url: str
    database: str
    database_user: str
    database_password: str
    database_host: str
    database_port: int
    addons_path: list[str]
    addons_dir: str | None
    filestore_volume: str
    environment_container: str
    language: str = ""
    author_name: str = ""
    author_email: str = ""
    history_dir: str | None = None
    resume: bool = True
    image: str = ""
    ai_mode: ConsoleAiMode = ConsoleAiMode.CODE
    business_dir: str | None = None

    @property
    def has_repository(self) -> bool:
        return self.addons_dir is not None

    @property
    def writes_repository(self) -> bool:
        """Only a code session may change the repository; a functional one reads it."""
        return self.has_repository and self.ai_mode is ConsoleAiMode.CODE


class OperatorSidecar:
    def __init__(self, docker: DockerClient, session_id: str, control_dir: Path) -> None:
        self.docker = docker
        self.session_id = session_id
        self.control_dir = control_dir
        self.container_id: str | None = None
        self.network_created = False

    @property
    def name(self) -> str:
        return f"operator_{self.session_id}"

    @property
    def network(self) -> str:
        return f"console-{self.session_id}"

    def environment(self, workspace: OperatorWorkspace) -> dict[str, str]:
        return {
            "DOOSERVICE_STAGE": workspace.stage,
            "DOOSERVICE_PROJECT": workspace.project_name,
            "DOOSERVICE_ENVIRONMENT": workspace.environment_name,
            "DOOSERVICE_SERVER": workspace.server,
            "DOOSERVICE_BRANCH": workspace.branch,
            "DOOSERVICE_BUILD_URL": workspace.build_url,
            "DOOSERVICE_CONTROL_SOCKET": f"{OPERATOR_CONTROL_DIR}/{OPERATOR_CONTROL_SOCKET}",
            "ODOO_VERSION": workspace.odoo_version,
            "ADDONS_PATH": ",".join(workspace.addons_path),
            "PGHOST": workspace.database_host,
            "PGPORT": str(workspace.database_port),
            "PGUSER": workspace.database_user,
            "PGPASSWORD": workspace.database_password,
            "PGDATABASE": workspace.database,
            "PGAPPNAME": "dooservice-console",
            "DOOSERVICE_LANGUAGE": workspace.language,
            "DOOSERVICE_AI_MODE_CHOSEN": str(workspace.ai_mode),
            **self.read_only(workspace),
            **self.author(workspace),
            **self.history(workspace),
            **self.business(workspace),
        }

    @staticmethod
    def business(workspace: OperatorWorkspace) -> dict[str, str]:
        """Where the project's reading is, when this console has it."""
        return {} if workspace.business_dir is None else {"DOOSERVICE_BUSINESS": OPERATOR_BUSINESS}

    @staticmethod
    def history(workspace: OperatorWorkspace) -> dict[str, str]:
        """Where the AI tools keep the person's conversations, and whether to pick up the last."""
        if workspace.history_dir is None:
            return {}
        return {
            "DOOSERVICE_AI_HISTORY": OPERATOR_HISTORY,
            "DOOSERVICE_AI_RESUME": "1" if workspace.resume else "0",
            "OPENCODE_DB": f"{OPERATOR_HISTORY}/opencode/opencode.db",
        }

    @staticmethod
    def read_only(workspace: OperatorWorkspace) -> dict[str, str]:
        """On production every connection opens read only; the console's own tools lift it
        while changes are allowed, and only then."""
        if workspace.stage != "production":
            return {}
        return {"PGOPTIONS": "-c default_transaction_read_only=on"}

    @staticmethod
    def author(workspace: OperatorWorkspace) -> dict[str, str]:
        """Who signs the commits made in the session: the person who opened it."""
        if not workspace.author_name or not workspace.author_email:
            return {}
        return {
            "GIT_AUTHOR_NAME": workspace.author_name,
            "GIT_AUTHOR_EMAIL": workspace.author_email,
            "GIT_COMMITTER_NAME": workspace.author_name,
            "GIT_COMMITTER_EMAIL": workspace.author_email,
        }

    def tmpfs(self, workspace: OperatorWorkspace) -> dict[str, str]:
        """Without a repository, the addons directory is an empty read-only mount of its own."""
        if workspace.has_repository:
            return dict(OPERATOR_TMPFS)
        return {**OPERATOR_TMPFS, ODOO_ADDONS_DIR: OPERATOR_NO_ADDONS_TMPFS}

    def volumes(self, workspace: OperatorWorkspace) -> dict[str, dict[str, str]]:
        volumes = {
            workspace.filestore_volume: {"bind": ODOO_DATA_DIR, "mode": "rw"},
            str(self.control_dir): {"bind": OPERATOR_CONTROL_DIR, "mode": "ro"},
        }
        if workspace.addons_dir is not None:
            mode = "rw" if workspace.writes_repository else "ro"
            volumes[workspace.addons_dir] = {"bind": ODOO_ADDONS_DIR, "mode": mode}
            pools = Layout.containing(Path(workspace.addons_dir)).pools_dir
            if pools.is_dir():
                volumes[str(pools)] = {"bind": str(pools), "mode": "ro"}
        if workspace.history_dir is not None:
            volumes[workspace.history_dir] = {"bind": OPERATOR_HISTORY, "mode": "rw"}
        if workspace.business_dir is not None:
            volumes[workspace.business_dir] = {"bind": OPERATOR_BUSINESS, "mode": "ro"}
        return volumes

    def labels(self, workspace: OperatorWorkspace, remote_url: str | None) -> dict[str, str]:
        """Enough to clean up after a session the agent did not live to close."""
        labels = {LABEL_CONSOLE_SESSION: self.session_id, LABEL_CONSOLE_ENVIRONMENT: workspace.environment_id}
        if workspace.addons_dir is not None:
            labels[LABEL_CONSOLE_ADDONS] = workspace.addons_dir
        if remote_url is not None:
            labels[LABEL_CONSOLE_REMOTE] = remote_url
        return labels

    async def start(self, workspace: OperatorWorkspace, remote_url: str | None) -> str:
        labels = self.labels(workspace, remote_url)
        await self.docker.create_network(self.network, {LABEL_CONSOLE_SESSION: self.session_id})
        self.network_created = True
        await self.docker.connect_container(self.network, PGDOG_CONTAINER_NAME)
        self.container_id = await self.docker.run_hardened(
            workspace.image or f"{OPERATOR_IMAGE}:{workspace.odoo_version}",
            self.name,
            user=OPERATOR_USER,
            environment=self.environment(workspace),
            volumes=self.volumes(workspace),
            network=self.network,
            labels=labels,
            tmpfs=self.tmpfs(workspace),
            mem_limit=OPERATOR_MEMORY_LIMIT,
            nano_cpus=OPERATOR_NANO_CPUS,
            pids_limit=OPERATOR_PIDS_LIMIT,
            working_dir=ODOO_ADDONS_DIR if workspace.has_repository else OPERATOR_HOME,
        )
        return self.container_id

    async def stop(self) -> None:
        """Take down whatever was started, whatever order it failed in."""
        if self.container_id is not None:
            await self.docker.remove_container(self.container_id, force=True)
            self.container_id = None
        if self.network_created:
            await self.remove_network(self.docker, self.network)
            self.network_created = False

    @staticmethod
    async def remove_network(docker: DockerClient, network: str) -> None:
        """pgdog is let go of first: a network with a container still on it cannot go."""
        try:
            await docker.disconnect_container(network, PGDOG_CONTAINER_NAME)
        except Exception:
            log.debug("pgdog was not on %s", network, exc_info=True)
        try:
            await docker.remove_network(network)
        except Exception:
            log.warning("Could not remove console network %s", network, exc_info=True)
