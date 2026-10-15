"""The operator container a build runs in, on the scratch database and the lent working copy.

The same hardened operator a console gets, with the scratch role's credentials instead
of the environment's and a filestore of its own: whatever runs inside, the AI included,
reaches no other database and no record of the environment.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import shutil

from dooservice_docker import DockerClient

from ...console.sidecar import OperatorSidecar, OperatorWorkspace
from .constants import OUTPUT_KEPT


class StepResult:
    def __init__(self, passed: bool, output: str) -> None:
        self.passed = passed
        self.output = output

    @property
    def tail(self) -> str:
        return self.output.strip()[-OUTPUT_KEPT:]


class BuildSession:
    def __init__(self, docker: DockerClient, name: str, control_dir: Path, workspace: OperatorWorkspace) -> None:
        self.docker = docker
        self.control_dir = control_dir
        self.workspace = workspace
        self.sidecar = OperatorSidecar(docker, name, control_dir)

    async def start(self) -> None:
        self.control_dir.mkdir(parents=True, exist_ok=True)
        await self.sidecar.start(self.workspace, None)

    async def run(self, command: list[str], timeout: int, environment: dict[str, str] | None = None) -> StepResult:
        container = self.sidecar.container_id
        if container is None:
            return StepResult(False, "the build container is not running")
        try:
            done = await asyncio.wait_for(self.docker.run_command(container, command, environment), timeout)
        except TimeoutError:
            return StepResult(False, f"{command[0]} did not finish within {timeout} seconds")
        return StepResult(done.exit_code == 0, done.output)

    async def stop(self) -> None:
        try:
            await self.sidecar.stop()
        finally:
            await self.docker.remove_volume(self.workspace.filestore_volume)
            shutil.rmtree(self.control_dir, ignore_errors=True)
