"""Acting on an environment's filestore from an Odoo container that mounts it.

Odoo keeps the filestore in a Docker volume this agent cannot read from the host, so
listing it, filling it and moving its files run in a one-shot container of the
environment's own image, with the programs of `scripts` copied next to the backup.
"""

from __future__ import annotations

from pathlib import Path

from dooservice_docker import DockerClient
from dooservice_models import Environment, ExecResult

from ...platform.pins import ImagePins
from .tools import ContainerTools
from .work_files import WorkFiles


class FilestoreTools:
    def __init__(self, docker: DockerClient, pins: ImagePins, tools: ContainerTools) -> None:
        self.docker = docker
        self.pins = pins
        self.tools = tools

    async def run(self, environment: Environment, command: list[str], source: Environment | None = None) -> ExecResult:
        self.tools.install()
        return await self.docker.run_ephemeral(
            image=self.pins.odoo(environment.odoo_version),
            command=command,
            network=self.tools.network(),
            volumes=self.tools.mounts(environment, source),
        )

    async def listing(self, environment: Environment, work: WorkFiles) -> tuple[dict[str, int], ExecResult]:
        """Every file Odoo named after its content, with its size."""
        tools = self.tools
        command = tools.filestore("list", tools.filestore_of(environment), tools.inside(work.listing))
        result = await self.run(environment, command)
        found: dict[str, int] = {}
        if result.exit_code == 0:
            for line in work.listing.read_text().splitlines():
                digest, _, size = line.partition("\t")
                found[digest] = int(size)
        work.listing.unlink(missing_ok=True)
        return found, result

    async def fill(
        self, environment: Environment, wanted: list[str], work: WorkFiles, source: Environment | None = None
    ) -> tuple[list[str], ExecResult]:
        """Add `wanted` to the filestore, copying what `source` has. Says which files nobody
        here has, to be brought from the bucket. Removes nothing: see `prune`."""
        tools = self.tools
        work.write(work.wanted, wanted)
        command = tools.filestore(
            "fill", tools.filestore_of(environment), tools.inside(work.wanted), tools.inside(work.missing)
        )
        if source is not None:
            command.append(tools.source_filestore_of(source))
        try:
            result = await self.run(environment, command, source)
            absent = work.missing.read_text().split() if result.exit_code == 0 else []
        finally:
            work.wanted.unlink(missing_ok=True)
            work.missing.unlink(missing_ok=True)
        return absent, result

    async def prune(self, environment: Environment, wanted: list[str], work: WorkFiles) -> ExecResult:
        """Remove what `wanted` does not name, once the restore it belongs to has succeeded."""
        tools = self.tools
        work.write(work.wanted, wanted)
        command = tools.filestore("prune", tools.filestore_of(environment), tools.inside(work.wanted))
        try:
            return await self.run(environment, command)
        finally:
            work.wanted.unlink(missing_ok=True)

    async def unpack(self, environment: Environment, archive: Path) -> ExecResult:
        """An Odoo zip's files into a folder beside the filestore."""
        tools = self.tools
        command = tools.filestore("unpack", tools.staged_filestore_of(environment), tools.inside(archive))
        return await self.run(environment, command)

    async def exchange(self, environment: Environment, action: str) -> ExecResult:
        """`take`: the unpacked folder becomes the filestore. `untake` undoes it, `settle` drops what it replaced,
        `clear` drops what was unpacked."""
        tools = self.tools
        command = tools.filestore(
            action,
            tools.filestore_of(environment),
            tools.staged_filestore_of(environment),
            tools.replaced_filestore_of(environment),
        )
        return await self.run(environment, command)

    async def transfer(
        self, environment: Environment, action: str, signed: dict[str, str], work: WorkFiles, root: str = ""
    ) -> tuple[list[str], ExecResult]:
        """Send (`put`) or bring back (`get`) these files; says which did not make it."""
        tools = self.tools
        work.write(work.signed, [f"{digest}\t{url}" for digest, url in signed.items()])
        command = tools.transfer(
            action, tools.inside(work.signed), root or tools.filestore_of(environment), tools.inside(work.failed)
        )
        try:
            result = await self.run(environment, command)
            lost = work.failed.read_text().split() if result.exit_code == 0 else list(signed)
        finally:
            work.signed.unlink(missing_ok=True)
            work.failed.unlink(missing_ok=True)
        return lost, result
