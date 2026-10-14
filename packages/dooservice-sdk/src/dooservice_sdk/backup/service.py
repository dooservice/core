"""Backup and restore for Odoo environments via ephemeral containers.

Nothing here holds a storage credential. Where a backup goes is the orchestrator's
answer, and it arrives as a set of URLs that expire; this only ever moves bytes.
"""

from __future__ import annotations

from datetime import UTC, datetime
import logging
from pathlib import Path
import uuid
from uuid import UUID
import zipfile

from dooservice_db_agent import BackupRepository, DeploymentRepository, EnvironmentRepository
from dooservice_docker import DockerClient
from dooservice_models import (
    DOOSERVICE_NETWORK_NAME,
    ODOO_BACKUPS_DIR,
    ODOO_DATA_DIR,
    Backup,
    BackupSource,
    BackupStatus,
    BackupType,
    DeploymentStatus,
    Environment,
    EnvironmentMode,
    StorageType,
)
from dooservice_protocol import BackupOrigin

from ..environments.odoo import OdooContainer
from ..errors import (
    BackupFailedError,
    BackupNotFoundError,
    RestoreFailedError,
)
from ..platform.pins import ImagePins
from .checksum import Fingerprint
from .local_copies import LocalCopies
from .orchestrated import OrchestratorStorage
from .retention import Retention

log = logging.getLogger(__name__)


class BackupService:
    def __init__(
        self,
        docker: DockerClient,
        projects_dir: Path,
        storage: OrchestratorStorage | None = None,
        pins: ImagePins | None = None,
    ) -> None:
        self.docker = docker
        self.projects_dir = projects_dir
        self.storage = storage
        self.pins = pins or ImagePins()

    def backups_dir(self, project_name: str, env_name: str) -> Path:
        return self.projects_dir / project_name / env_name / "backups"

    async def create(
        self,
        environment: Environment,
        project_name: str,
        *,
        backup_type: BackupType = BackupType.FULL,
        description: str = "",
        source: BackupSource = BackupSource.MANUAL,
        offsite: bool = True,
    ) -> Backup:
        """Dump the environment, fingerprint the file and send it wherever it goes.

        `offsite` False keeps it on this server only. A development deploy takes one of
        these on every pull, they matter for a few hours, and uploading each of them was
        bandwidth and storage spent on nothing.
        """
        host_dir = self.backups_dir(project_name, environment.name)
        host_dir.mkdir(parents=True, exist_ok=True)

        ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        filename = f"{ts}-{source.value}-{backup_type.value}.zip"
        container_path = f"{ODOO_BACKUPS_DIR}/{filename}"
        backup = Backup(
            id=uuid.uuid4(),
            environment_id=environment.id,
            environment_name=environment.name,
            project_name=project_name,
            backup_type=backup_type,
            storage_type=StorageType.LOCAL,
            filename=filename,
            size_bytes=0,
            description=description,
            status=BackupStatus.IN_PROGRESS,
            source=source,
        )
        await BackupRepository.save(backup)

        try:
            result = await self.docker.run_ephemeral(
                image=self.pins.odoo(environment.odoo_version),
                command=OdooContainer.build_dump_cmd(
                    environment,
                    container_path,
                    with_filestore=(backup_type == BackupType.FULL),
                ),
                network=DOOSERVICE_NETWORK_NAME,
                volumes={
                    f"odoo_data_{environment.id.hex}": ODOO_DATA_DIR,
                    str(host_dir): ODOO_BACKUPS_DIR,
                },
            )
            if result.exit_code != 0:
                raise BackupFailedError(result.output.strip())

            size = (host_dir / filename).stat().st_size
            backup.sha256 = await Fingerprint.taken(host_dir / filename)
            backup.size_bytes = size
            stored_filename, storage_type = filename, StorageType.LOCAL
            if offsite:
                stored_filename, storage_type = await self.store(backup, environment, host_dir, filename, size)

            await BackupRepository.update_status(
                backup.id,
                BackupStatus.COMPLETED,
                filename=stored_filename,
                size_bytes=size,
                storage_type=storage_type,
                sha256=backup.sha256,
            )
            backup.filename = stored_filename
            backup.storage_type = storage_type
            backup.size_bytes = size
            backup.status = BackupStatus.COMPLETED
        except Exception as exc:
            (host_dir / filename).unlink(missing_ok=True)
            await BackupRepository.update_status(backup.id, BackupStatus.FAILED)
            backup.status = BackupStatus.FAILED
            if not isinstance(exc, BackupFailedError):
                raise BackupFailedError(str(exc)) from exc
            raise

        return backup

    async def store(
        self, backup: Backup, environment: Environment, host_dir: Path, filename: str, size: int
    ) -> tuple[str, StorageType]:
        """Copy the finished backup to wherever the orchestrator says, if anywhere.

        Where it goes is decided after the dump succeeds, not before: until the file
        exists there is nothing to place, and asking earlier would mean holding signed
        URLs through however long a database takes to dump.

        One destination that answers is enough to call it stored — refusing to count a
        backup because the third bucket was unreachable would be worse than the
        alternative. If none answer the file stays here, which is where every backup
        lived before there was anywhere else to put one.
        """
        if self.storage is None:
            return filename, StorageType.LOCAL

        plans = await self.storage.plan_upload(
            str(backup.id), str(environment.id), backup.project_name, environment.name, filename, size, backup.sha256
        )
        if not plans:
            return filename, StorageType.LOCAL

        local_path = host_dir / filename
        stored = 0
        for plan in plans:
            plan["backup_id"] = str(backup.id)
            if await self.storage.upload(local_path, plan):
                stored += 1

        if stored == 0:
            return filename, StorageType.LOCAL

        if LocalCopies.worth_keeping(backup, host_dir):
            LocalCopies.release(host_dir, await BackupRepository.list_for_environment(environment.id), backup.id)
        else:
            local_path.unlink(missing_ok=True)
        return plans[0]["object_key"], StorageType.S3

    async def restore(
        self,
        backup: Backup,
        environment: Environment,
        project_name: str,
        *,
        safety_copy: bool = True,
        origin: str = BackupOrigin.ANY,
    ) -> Backup | None:
        """Put a backup back into an environment, without ever losing what was there for nothing.

        `odoo db load --force` drops the database and the filestore first and only then
        looks at the file, so everything that can be checked is checked before anything
        is touched: the backup is a completed one of this project, the file is here and
        is a whole zip with a database dump in it. Then a full backup of the environment
        as it is is taken, and if that fails nothing is restored. Says that backup.

        A backup of the database only carries no filestore, and loading it used to delete
        every attachment the environment had. The filestore is moved aside before the
        load and put back after it, so a database-only restore leaves the files alone.

        `origin` is where the file comes from, as `fetch` takes it.
        """
        if backup.status is not BackupStatus.COMPLETED:
            raise RestoreFailedError("only a completed backup can be restored")
        if backup.project_name != project_name:
            raise RestoreFailedError("that backup belongs to another project")

        host_dir = self.backups_dir(backup.project_name, backup.environment_name)
        local_path, fetched = await self.fetch(backup, origin)

        try:
            self.ensure_whole(local_path)
            safety = None
            if safety_copy:
                safety = await self.create(
                    environment,
                    project_name,
                    backup_type=BackupType.FULL,
                    description=f"Before restoring the backup of {backup.created_at[:16]}",
                )
            await self.load(backup, environment, host_dir, local_path.name)
        finally:
            if fetched:
                local_path.unlink(missing_ok=True)
        return safety

    async def fetch(self, backup: Backup, origin: str = BackupOrigin.ANY) -> tuple[Path, bool]:
        """The file of a backup on this disk, and whether it was downloaded to get it.

        A stored backup whose file is still kept here is not downloaded again, unless
        `origin` asks for a stored copy: `primary` or `vault` downloads from there, next to
        the copy kept here so that one stays, and `server` refuses to download at all.
        Whatever the file, it has to match the fingerprint taken when it was made: a
        restore from a file that changed since is a restore of something else.
        """
        host_dir = self.backups_dir(backup.project_name, backup.environment_name)
        host_dir.mkdir(parents=True, exist_ok=True)
        path = LocalCopies.path(host_dir, backup)
        stored = backup.storage_type == StorageType.S3
        asked_elsewhere = origin not in (BackupOrigin.ANY, BackupOrigin.SERVER)
        fetched = stored and (asked_elsewhere or not path.is_file())
        if fetched and origin == BackupOrigin.SERVER:
            raise RestoreFailedError("this server keeps no copy of that backup")
        if fetched:
            if path.is_file():
                path = path.with_name(f"fetched-{path.name}")
            if self.storage is None:
                raise RestoreFailedError("this server has nowhere to fetch stored backups from")
            if not await self.storage.download(str(backup.id), path, origin):
                path.unlink(missing_ok=True)
                raise RestoreFailedError("could not fetch that backup from where it is stored")
        if path.is_file() and not await Fingerprint.matches(path, backup.sha256):
            if fetched:
                path.unlink(missing_ok=True)
            raise RestoreFailedError("the backup file does not match the fingerprint taken when it was made")
        return path, fetched

    @staticmethod
    def ensure_whole(path: Path) -> None:
        """The file is there, is a zip whose every member reads back, and holds a dump."""
        if not path.is_file():
            raise RestoreFailedError("the backup file is not on this server")
        if not zipfile.is_zipfile(path):
            raise RestoreFailedError("the backup file is not a zip")
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise RestoreFailedError("the backup file is damaged")
            if "dump.sql" not in archive.namelist():
                raise RestoreFailedError("the backup file holds no database dump")

    async def load(self, backup: Backup, environment: Environment, host_dir: Path, filename: str) -> None:
        container_path = f"{ODOO_BACKUPS_DIR}/{filename}"
        command = OdooContainer.build_load_cmd(environment, container_path)
        if backup.backup_type == BackupType.DATABASE:
            command = OdooContainer.keeping_the_filestore(environment, command)
        await self.docker.stop_container(environment.container())
        try:
            result = await self.docker.run_ephemeral(
                image=self.pins.odoo(environment.odoo_version),
                command=command,
                network=DOOSERVICE_NETWORK_NAME,
                volumes={
                    f"odoo_data_{environment.id.hex}": ODOO_DATA_DIR,
                    str(host_dir): ODOO_BACKUPS_DIR,
                },
            )
        finally:
            await self.docker.start_container(environment.container())
        if result.exit_code != 0:
            raise RestoreFailedError(result.output.strip())

    async def get(self, backup_id: UUID) -> Backup:
        backup = await BackupRepository.get(backup_id)
        if backup is None:
            raise BackupNotFoundError(backup_id)
        return backup

    async def list(self, environment_id: UUID) -> list[Backup]:
        return await BackupRepository.list_for_environment(environment_id)

    async def drop(self, backup: Backup, project_name: str) -> bool:
        """Remove the file and mark the backup DROPPED — only once the file is gone.

        The record is kept as history. A copy the orchestrator could not delete leaves
        the backup as it was, so the next round tries again instead of the bucket
        keeping an object nothing on file points at.
        """
        if not await self.remove_file(backup, project_name):
            log.warning("Backup %s kept: its stored copies could not be removed yet", backup.id)
            return False
        await BackupRepository.update_status(backup.id, BackupStatus.DROPPED)
        return True

    async def delete(self, backup: Backup, project_name: str) -> None:
        if not await self.remove_file(backup, project_name):
            raise BackupFailedError("its stored copies could not be removed; try again in a moment")
        await BackupRepository.delete(backup.id)

    async def apply_retention(self, environment_id: UUID, project_name: str, dry_run: bool = False) -> list[Backup]:
        """Let go of what the policy no longer keeps, and say what went.

        `dry_run` answers the same question without acting on it. Without it, what is
        returned is what actually went: a backup whose copies could not be removed is
        still there, and is not reported as retired.
        """
        backups = await BackupRepository.list_for_environment(environment_id)
        going = (await self.policy(environment_id)).retirable(backups)
        if dry_run:
            return going
        retired: list[Backup] = []
        for backup in going:
            try:
                if await self.drop(backup, project_name):
                    retired.append(backup)
            except Exception:
                log.exception("could not retire backup %s", backup.id)
        return retired

    @staticmethod
    async def policy(environment_id: UUID) -> Retention:
        """The retention of this environment now. The deployments are read for the ones
        that failed: their pre-deploy backup stays longer."""
        environment = await EnvironmentRepository.get(environment_id)
        deployments = await DeploymentRepository.list_for_environment(environment_id)
        return Retention(
            production=environment.mode == EnvironmentMode.PRODUCTION,
            now=datetime.now(UTC),
            failed_deploys=frozenset(
                deployment.backup_id
                for deployment in deployments
                if deployment.status == DeploymentStatus.FAILED and deployment.backup_id is not None
            ),
        )

    async def remove_file(self, backup: Backup, project_name: str) -> bool:
        """Get rid of the bytes, wherever they are. True once they are gone.

        A stored backup may have several copies and this agent does not track them —
        the orchestrator does, and removes them all when asked. The file kept here of a
        stored backup goes only after they do.
        """
        path = LocalCopies.path(self.backups_dir(project_name, backup.environment_name), backup)
        stored = backup.storage_type == StorageType.S3
        if stored and (self.storage is None or not await self.storage.forget(str(backup.id))):
            return False
        path.unlink(missing_ok=True)
        return True

    async def register_uploaded(
        self,
        environment: Environment,
        project_name: str,
        object_key: str,
        file_size: int,
        description: str = "",
        backup_id: str = "",
    ) -> Backup:
        """Record a backup somebody uploaded from a browser.

        The bytes went straight from the browser to the destination and the
        orchestrator closed the upload, so nothing here touches storage — but the row
        belongs on this side, where every other backup of this environment is listed.

        Nothing checks the key any more, because nothing here chose it: the
        orchestrator builds it from the organization it knows this server belongs to,
        signs for that exact path, and closes the upload against the copy it wrote
        down. A key this side could object to never reaches it.
        """
        backup = Backup(
            id=uuid.UUID(backup_id) if backup_id else uuid.uuid4(),
            environment_id=environment.id,
            environment_name=environment.name,
            project_name=project_name,
            backup_type=BackupType.FULL,
            storage_type=StorageType.S3,
            filename=object_key,
            size_bytes=file_size,
            description=description,
            status=BackupStatus.COMPLETED,
        )
        await BackupRepository.save(backup)
        return backup
