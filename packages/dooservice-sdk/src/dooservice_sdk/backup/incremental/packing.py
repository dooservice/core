"""Writing the zip Odoo restores: its plain dump, and the files under `filestore/`.

Each file is taken from the environment's filestore, or from the spare folder the
files it no longer has were brought into. Files go in stored, not compressed: most are
PDFs and images that are compressed already.
"""

from __future__ import annotations

from dooservice_models import Environment

from ...errors import BackupFailedError
from .filestore import FilestoreTools
from .output import ContainerOutput
from .work_files import WorkFiles


class OdooZipPack:
    def __init__(self, files: FilestoreTools) -> None:
        self.files = files

    async def pack(self, environment: Environment, work: WorkFiles, wanted: list[str]) -> None:
        tools = self.files.tools
        work.write(work.wanted, wanted)
        command = tools.filestore(
            "pack",
            tools.inside(work.export),
            tools.inside(work.sql),
            tools.inside(work.wanted),
            tools.filestore_of(environment),
            tools.inside(work.spare),
        )
        try:
            result = await self.files.run(environment, command)
        finally:
            work.wanted.unlink(missing_ok=True)
        if result.exit_code != 0:
            raise BackupFailedError(f"the download could not be put together: {ContainerOutput.tail(result)}")
