"""The small judgements around a backup: what an upload error says, when a deploy reuses
the backup it already has, and how a restore test reads what came back."""

from __future__ import annotations

from pathlib import Path
import uuid

import httpx

from dooservice_db_agent.repositories import BackupRepository
from dooservice_models import (
    POSTGRES_SUPERUSER,
    Backup,
    BackupSource,
    BackupStatus,
    BackupType,
    Environment,
    EnvironmentConfig,
    EnvironmentMode,
    ExecResult,
    StorageType,
)
from dooservice_sdk.backup.failure import Failure
from dooservice_sdk.backup.pre_deploy import PreDeployBackup
from dooservice_sdk.backup.service import BackupService
from dooservice_sdk.backup.verification import BackupVerification, Verdict
from dooservice_sdk.platform.pins import ImagePins

from .offline_docker import OfflineDocker

CAP = "<Error><Code>AccessDenied</Code><Message>storage cap exceeded</Message></Error>"


def test_a_refusal_quotes_the_provider() -> None:
    request = httpx.Request("PUT", "https://s3.example/part")
    error = httpx.HTTPStatusError("", request=request, response=httpx.Response(403, text=CAP, request=request))

    assert str(Failure(error)) == "HTTP 403 AccessDenied storage cap exceeded"


def test_a_dropped_connection_is_named_even_without_a_message() -> None:
    """It used to log nothing at all: "failed after 0 parts:"."""
    assert str(Failure(httpx.WriteError(""))) == "WriteError"


def test_a_restore_test_reads_its_figures() -> None:
    output = "errors=0\ntables=812\nusers=14\n"

    assert BackupVerification.figures(output) == {"errors": 0, "tables": 812, "users": 14}


class Ephemeral(OfflineDocker):
    def __init__(self, output: str = "errors=0\ntables=812\nusers=14\n") -> None:
        super().__init__()
        self.output = output
        self.env: dict[str, str] = {}
        self.command: list[str] = []
        self.steps: list[str] = []

    async def run_command(
        self, container_id: str, command: list[str], environment: dict[str, str] | None = None
    ) -> ExecResult:
        self.steps.append(command[-1])
        return ExecResult(exit_code=0, output="ALTER ROLE")

    async def run_ephemeral(
        self,
        image: str,
        command: list[str],
        *,
        env: dict[str, str] | None = None,
        network: str | None = None,
        volumes: dict[str, str] | None = None,
    ) -> ExecResult:
        self.env = env or {}
        self.command = command
        self.steps.append("restore")
        return ExecResult(exit_code=0, output=self.output)


def verification(docker: Ephemeral, tmp_path: Path) -> BackupVerification:
    return BackupVerification(BackupService(docker, tmp_path, pins=ImagePins(tmp_path)), "secret")


async def test_a_restore_test_signs_in_as_the_platform_superuser(tmp_path: Path) -> None:
    """It signed in as `postgres`, a role no server has, and every test failed on Sunday."""
    docker = Ephemeral()
    found = Verdict(backup_id="b")

    await verification(docker, tmp_path).load(tmp_path, found)

    assert docker.env["PGUSER"] == POSTGRES_SUPERUSER
    assert found.ok


async def test_the_superuser_is_given_the_configured_password_before_the_test_signs_in(tmp_path: Path) -> None:
    """The role keeps the password its volume was created with; the test signs in with the
    configured one. A server where the two differed failed every Sunday."""
    docker = Ephemeral()

    await verification(docker, tmp_path).load(tmp_path, Verdict(backup_id="b"))

    assert docker.steps == [f"ALTER ROLE {POSTGRES_SUPERUSER} PASSWORD 'secret'", "restore"]
    assert docker.env["PGPASSWORD"] == "secret"


class Counting(BackupService):
    def __init__(self, tmp_path: Path) -> None:
        super().__init__(OfflineDocker(), tmp_path)
        self.created: list[dict] = []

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
        self.created.append({"offsite": offsite, "source": source})
        return Backup(
            id=uuid.uuid4(),
            environment_id=environment.id,
            environment_name=environment.name,
            project_name=project_name,
            backup_type=backup_type,
            storage_type=StorageType.S3 if offsite else StorageType.LOCAL,
            filename="new.zip",
            source=source,
        )


def shop(mode: EnvironmentMode) -> Environment:
    return Environment(id=uuid.uuid4(), name="shop", project_id=uuid.uuid4(), mode=mode, config=EnvironmentConfig())


async def test_a_deploy_right_after_a_backup_uses_that_backup(db, tmp_path: Path) -> None:
    environment = shop(EnvironmentMode.PRODUCTION)
    manual = Backup(
        id=uuid.uuid4(),
        environment_id=environment.id,
        environment_name="shop",
        project_name="shop",
        backup_type=BackupType.FULL,
        storage_type=StorageType.S3,
        filename="a.zip",
        status=BackupStatus.COMPLETED,
        source=BackupSource.MANUAL,
    )
    await BackupRepository.save(manual)
    backups = Counting(tmp_path)

    taken = await PreDeployBackup(backups).take(environment, "shop", "main")

    assert taken.id == manual.id
    assert backups.created == []


async def test_a_development_pre_deploy_stays_on_the_server(db, tmp_path: Path) -> None:
    backups = Counting(tmp_path)

    await PreDeployBackup(backups).take(shop(EnvironmentMode.DEVELOPMENT), "shop", "dev")

    assert backups.created[0]["offsite"] is False
    assert backups.created[0]["source"] == BackupSource.PRE_DEPLOY


async def test_the_setting_newer_dumps_carry_does_not_fail_a_restore_test(tmp_path: Path) -> None:
    """pg_dump 18 writes `SET transaction_timeout`, which PostgreSQL 16 refuses; every
    restore test failed on that one line while the restore itself was whole."""
    docker = Ephemeral()

    await verification(docker, tmp_path).load(tmp_path, Verdict(backup_id="b"))

    assert "grep -vF 'unrecognized configuration parameter \"transaction_timeout\"'" in docker.command[-1]


async def test_a_failed_restore_test_says_which_errors_it_had(tmp_path: Path) -> None:
    output = 'errors=1\nerror: psql:/work/dump.sql:90: ERROR:  relation "x" does not exist\ntables=5\nusers=1\n'
    found = Verdict(backup_id="b")

    await verification(Ephemeral(output), tmp_path).load(tmp_path, found)

    assert not found.ok
    assert found.detail == 'psql:/work/dump.sql:90: ERROR:  relation "x" does not exist'
