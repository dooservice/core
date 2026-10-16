"""The test copy: `<db>_test` dumped inside Postgres, neutralised, served by the pooler, reused while fresh."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from dooservice_models import POSTGRES_CONTAINER_NAME, ExecResult
from dooservice_sdk.bootstrap.postgres import PostgresProvisioning
from dooservice_sdk.business.errors import CopyNotMadeError
from dooservice_sdk.business.store import BusinessStore
from dooservice_sdk.business.test_copy import TestCopy

from .business_checkout import PROJECT, Checkout
from .offline_docker import OfflineDocker


class CopyingDocker(OfflineDocker):
    def __init__(self, dump_exit: int = 0) -> None:
        super().__init__()
        self.dump_exit = dump_exit
        self.commands: list[list[str]] = []

    async def run_command(self, container_id: str, command: list[str], environment=None) -> ExecResult:
        assert container_id == POSTGRES_CONTAINER_NAME
        self.commands.append(command)
        if command[0] == "sh":
            return ExecResult(exit_code=self.dump_exit, output="pg_dump: error" if self.dump_exit else "")
        if "fetchmail_server" in command[-1]:
            return ExecResult(exit_code=1, output='ERROR:  relation "fetchmail_server" does not exist')
        return ExecResult(exit_code=0, output="")


class RecordingPostgres(PostgresProvisioning):
    def __init__(self) -> None:
        super().__init__(OfflineDocker())
        self.statements: list[str] = []

    async def drop_database(self, database: str) -> None:
        self.statements.append(f"DROP {database}")

    async def sql(self, statement: str, database: str = "postgres") -> None:
        self.statements.append(statement)


class RecordingPgDog:
    def __init__(self) -> None:
        self.added: list[tuple[str, str]] = []

    async def add_database(self, database: str, user: str, password: str, workers: int = 1) -> None:
        self.added.append((database, user))


class Server:
    def __init__(self, tmp_path: Path, dump_exit: int = 0) -> None:
        self.environment = Checkout.make(tmp_path)
        self.environment.config.pg_db_user = "acme_user"
        self.environment.config.pg_db_password = "secret"
        self.docker = CopyingDocker(dump_exit)
        self.postgres = RecordingPostgres()
        self.pgdog = RecordingPgDog()
        self.store = BusinessStore(tmp_path, PROJECT)
        self.copy = TestCopy(self.docker, self.postgres, self.pgdog, self.store)  # type: ignore[arg-type]


async def test_the_copy_is_dumped_inside_postgres_neutralised_and_served(tmp_path: Path) -> None:
    server = Server(tmp_path)

    copy_at = await server.copy.ensure(server.environment)

    assert server.postgres.statements == ["DROP acme_test", "CREATE DATABASE acme_test OWNER acme_user"]
    pipeline = next(command for command in server.docker.commands if command[0] == "sh")[-1]
    assert pipeline == "pg_dump -U dooservice_admin acme | psql -U dooservice_admin -q -d acme_test"
    neutralised = [command[-1] for command in server.docker.commands if command[0] == "psql"]
    assert "UPDATE ir_mail_server SET active = false" in neutralised
    assert "UPDATE ir_cron SET active = false" in neutralised
    assert "UPDATE payment_provider SET state = 'disabled'" in neutralised
    targets = {command[command.index("-d") + 1] for command in server.docker.commands if command[0] == "psql"}
    assert targets == {"acme_test"}
    assert server.pgdog.added == [("acme_test", "acme_user")]
    assert server.store.read(server.store.test_copy)["copy_at"] == copy_at


async def test_a_fresh_copy_is_reused_and_an_old_one_made_again(tmp_path: Path) -> None:
    server = Server(tmp_path)
    first = await server.copy.ensure(server.environment)

    again = await server.copy.ensure(server.environment)
    old = datetime.fromisoformat(first) + timedelta(hours=7)

    assert again == first
    assert len(server.pgdog.added) == 1
    assert server.copy.fresh(server.environment, old) == ""
    assert server.copy.fresh(server.environment, datetime.now(UTC)) == first


async def test_a_copy_a_plan_was_applied_to_is_forgotten(tmp_path: Path) -> None:
    server = Server(tmp_path)
    await server.copy.ensure(server.environment)

    server.copy.forget()

    assert server.copy.fresh(server.environment) == ""


async def test_a_dump_that_fails_leaves_no_copy(tmp_path: Path) -> None:
    server = Server(tmp_path, dump_exit=1)

    with pytest.raises(CopyNotMadeError, match="acme_test could not be made: pg_dump: error"):
        await server.copy.ensure(server.environment)

    assert server.postgres.statements[-1] == "DROP acme_test"
    assert server.pgdog.added == []
