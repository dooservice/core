"""Putting an Odoo zip into an environment without dropping anything first.

`odoo db load --force` drops the database and the filestore and only then reads the file.
Here the zip's SQL is loaded beside the real database and its files beside the real
filestore, and both take the real names only when both are whole.
"""

from __future__ import annotations

import asyncio
from contextlib import AbstractAsyncContextManager
from pathlib import Path
import shutil
import zipfile

from dooservice_models import Environment

from ...errors import RestoreFailedError
from .database import PostgresTools
from .filestore import FilestoreTools
from .output import ContainerOutput
from .work_files import WorkFiles


class ZipLoad:
    def __init__(self, postgres: PostgresTools, files: FilestoreTools) -> None:
        self.postgres = postgres
        self.files = files

    async def into(
        self,
        environment: Environment,
        archive: Path,
        *,
        keep_files: bool,
        stopped: AbstractAsyncContextManager[object],
    ) -> None:
        """`keep_files` is a backup of the database alone: the filestore stays as it is.

        The SQL and the files are loaded side by side while Odoo keeps running; only taking
        the real names happens inside `stopped`.
        """
        work = WorkFiles.of(archive.parent, archive.name)
        staged, unpacked = await asyncio.gather(
            self.stage(environment, archive, work),
            self.unpack(environment, archive, keep_files),
            return_exceptions=True,
        )
        for failure in (staged, unpacked):
            if isinstance(failure, BaseException):
                if not keep_files:
                    await self.files.exchange(environment, "clear")
                await self.postgres.discard(environment, archive.parent)
                raise failure
        async with stopped:
            if keep_files:
                await self.swapped(environment, archive.parent)
                return
            await self.exchanged(environment, archive.parent)

    async def stage(self, environment: Environment, archive: Path, work: WorkFiles) -> None:
        try:
            await asyncio.to_thread(self.extract, archive, work.sql)
            staged = await self.postgres.stage_plain(environment, work.sql)
            if staged.exit_code != 0:
                raise RestoreFailedError(staged.output.strip())
        finally:
            work.sql.unlink(missing_ok=True)

    async def unpack(self, environment: Environment, archive: Path, keep_files: bool) -> None:
        if keep_files:
            return
        unpacked = await self.files.unpack(environment, archive)
        if unpacked.exit_code != 0:
            raise RestoreFailedError(f"the filestore could not be unpacked: {ContainerOutput.tail(unpacked)}")

    async def exchanged(self, environment: Environment, folder: Path) -> None:
        taken = await self.files.exchange(environment, "take")
        if taken.exit_code != 0:
            await self.files.exchange(environment, "untake")
            await self.files.exchange(environment, "clear")
            await self.postgres.discard(environment, folder)
            raise RestoreFailedError(f"the filestore could not be replaced: {ContainerOutput.tail(taken)}")
        try:
            await self.swapped(environment, folder)
        except RestoreFailedError:
            await self.files.exchange(environment, "untake")
            await self.files.exchange(environment, "clear")
            raise
        await self.files.exchange(environment, "settle")

    async def swapped(self, environment: Environment, folder: Path) -> None:
        result = await self.postgres.swap(environment, folder)
        if result.exit_code != 0:
            raise RestoreFailedError(result.output.strip())

    @staticmethod
    def extract(archive: Path, sql: Path) -> None:
        with zipfile.ZipFile(archive) as packed, packed.open("dump.sql") as dump, sql.open("wb") as out:
            shutil.copyfileobj(dump, out)
