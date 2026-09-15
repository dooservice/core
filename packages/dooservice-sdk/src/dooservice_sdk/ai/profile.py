"""Reading how an environment's Odoo is set up, for the company profile.

The same runner image a case uses, started in profile mode: it reads configuration with
the environment's read-only user, prints the profile as one line of JSON and exits. No
model is called, nothing is mounted, and the container is gone before the answer is sent.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging

import msgspec

from dooservice_docker import DockerClient
from dooservice_models.constants import (
    CASE_MEMORY_LIMIT,
    CASE_NANO_CPUS,
    CASE_PIDS_LIMIT,
    CASE_PROFILE_MAX_SECONDS,
    CASE_RUNNER_IMAGE,
    CASE_TMPFS,
    OPERATOR_USER,
    PGDOG_CONTAINER_NAME,
)

from ..console.sidecar import OperatorSidecar
from ..errors import ProfileNotReadError
from .readonly import ReadOnlyRole
from .turn import LABEL_CASE, LOG_TAIL_EVERYTHING
from .workspace import CaseWorkspace

log = logging.getLogger(__name__)

PROFILE_MODE = "profile"


class ProfileDiscovery:
    def __init__(self, docker: DockerClient, readonly: ReadOnlyRole, workspace: CaseWorkspace) -> None:
        self.docker = docker
        self.readonly = readonly
        self.workspace = workspace
        self.container_id: str | None = None
        self.network_created = False

    @property
    def key(self) -> str:
        return f"profile-{self.workspace.environment_id}"

    async def discover(self) -> dict:
        try:
            return await asyncio.wait_for(self.read(), timeout=CASE_PROFILE_MAX_SECONDS)
        except TimeoutError as error:
            raise ProfileNotReadError("it took too long") from error
        finally:
            await self.release()

    async def read(self) -> dict:
        reader = await self.readonly.ensure(
            self.workspace.database, self.workspace.owner, self.workspace.owner_password,
        )
        if not await self.docker.image_present(CASE_RUNNER_IMAGE):
            await self.docker.pull_image(CASE_RUNNER_IMAGE)
        network = f"case-{self.key}"
        await self.docker.create_network(network, {LABEL_CASE: self.key})
        self.network_created = True
        await self.docker.connect_container(network, PGDOG_CONTAINER_NAME)
        self.container_id = await self.docker.run_hardened(
            CASE_RUNNER_IMAGE,
            f"case_{self.key}",
            user=OPERATOR_USER,
            environment={**self.workspace.environment(reader), "DOOSERVICE_RUNNER_MODE": PROFILE_MODE},
            volumes={},
            network=network,
            labels={LABEL_CASE: self.key},
            tmpfs=dict(CASE_TMPFS),
            mem_limit=CASE_MEMORY_LIMIT,
            nano_cpus=CASE_NANO_CPUS,
            pids_limit=CASE_PIDS_LIMIT,
            working_dir="/tmp",
        )
        profile: dict | None = None
        failure = ""
        stream = await self.docker.open_log_stream(self.container_id, LOG_TAIL_EVERYTHING, True)
        try:
            async for line in stream.lines():
                if not line.startswith("{"):
                    log.info("profile %s runner: %s", self.workspace.environment_id, line)
                    continue
                with contextlib.suppress(msgspec.DecodeError):
                    message = msgspec.json.decode(line)
                    if message.get("type") == PROFILE_MODE:
                        profile = message.get("profile") or {}
                    elif message.get("type") == "error":
                        failure = str(message.get("text", ""))
        finally:
            await stream.close()
        await self.docker.wait_container(self.container_id)
        if profile is None:
            raise ProfileNotReadError(failure or "the runner did not answer")
        return profile

    async def release(self) -> None:
        if self.container_id is not None:
            with contextlib.suppress(Exception):
                await self.docker.remove_container(self.container_id, force=True)
            self.container_id = None
        if self.network_created:
            await OperatorSidecar.remove_network(self.docker, f"case-{self.key}")
            self.network_created = False
