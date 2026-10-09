"""A job cut off by a restart is reported and rolled back when the agent starts again."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar, cast
import uuid

import pytest

from dooservice_models import Environment, EnvironmentConfig, EnvironmentMode, EnvironmentNotFoundError
from dooservice_sdk import DooServiceSDK
from dooservice_sdk.jobs import dispatcher as dispatcher_module, recovery
from dooservice_sdk.jobs.dispatcher import WorkflowDispatcher
from dooservice_sdk.jobs.journal import JobJournal


def new_environment() -> Environment:
    return Environment(
        id=uuid.uuid4(), name="shop-development-ab12", project_id=uuid.uuid4(), mode=EnvironmentMode.DEVELOPMENT,
        config=EnvironmentConfig(pg_db_name="db_ab12", pg_db_user="usr_ab12"),
    )


class Reports:
    def __init__(self) -> None:
        self.completed: dict[str, dict] = {}
        self.failed: dict[str, str] = {}

    async def on_completed(self, job_id: str, result: dict) -> None:
        self.completed[job_id] = result

    async def on_failed(self, job_id: str, error: str) -> None:
        self.failed[job_id] = error


class Rollback:
    undone: ClassVar[list[tuple[Environment, list[str]]]] = []

    def __init__(self, _environments) -> None:
        pass

    async def undo(self, environment: Environment, files: list[str] | None = None) -> list[str]:
        Rollback.undone.append((environment, list(files or [])))
        return []


@pytest.fixture
def rollback(monkeypatch: pytest.MonkeyPatch) -> type[Rollback]:
    Rollback.undone = []
    monkeypatch.setattr(recovery, "EnvironmentRollback", Rollback)
    return Rollback


def settled(journal: JobJournal, reports: Reports):
    cut_off = recovery.CutOffJobs(cast("DooServiceSDK", SimpleNamespace(environments=None)), journal)
    return cut_off.settle(reports.on_completed, reports.on_failed)


def saved_ones(monkeypatch: pytest.MonkeyPatch, saved: set[uuid.UUID]) -> None:
    async def get(environment_id: uuid.UUID) -> Environment:
        if environment_id not in saved:
            raise EnvironmentNotFoundError(str(environment_id))
        return new_environment()
    monkeypatch.setattr(recovery.EnvironmentRepository, "get", staticmethod(get))


def test_the_journal_keeps_what_a_job_is_creating(tmp_path: Path) -> None:
    journal = JobJournal(tmp_path)
    environment = new_environment()
    journal.open("job-1", "env.clone")
    journal.creating("job-1", environment)
    journal.leaving("job-1", tmp_path / "clone.zip")
    [entry] = journal.cut_off()
    assert (entry.kind, entry.creating, entry.files) == ("env.clone", environment, [str(tmp_path / "clone.zip")])
    journal.close("job-1")
    assert journal.cut_off() == []


async def test_a_cut_off_clone_is_rolled_back_and_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rollback: type[Rollback]
) -> None:
    journal = JobJournal(tmp_path)
    environment = new_environment()
    journal.open("job-1", "env.clone")
    journal.creating("job-1", environment)
    saved_ones(monkeypatch, set())
    reports = Reports()
    await settled(journal, reports)
    assert rollback.undone == [(environment, [])]
    assert "restarted" in reports.failed["job-1"]
    assert journal.cut_off() == []


async def test_a_clone_that_saved_its_environment_is_completed_not_undone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rollback: type[Rollback]
) -> None:
    journal = JobJournal(tmp_path)
    environment = new_environment()
    journal.open("job-1", "env.clone")
    journal.creating("job-1", environment)
    saved_ones(monkeypatch, {environment.id})
    reports = Reports()
    await settled(journal, reports)
    assert rollback.undone == []
    assert reports.completed["job-1"]["environment_id"] == str(environment.id)


async def test_a_job_whose_report_fails_is_settled_on_the_next_start(tmp_path: Path, rollback: type[Rollback]) -> None:
    journal = JobJournal(tmp_path)
    journal.open("job-1", "env.deploy")

    async def unreachable(job_id: str, error: str) -> None:
        raise ConnectionError

    cut_off = recovery.CutOffJobs(cast("DooServiceSDK", SimpleNamespace(environments=None)), journal)
    await cut_off.settle(Reports().on_completed, unreachable)
    assert [entry.job_id for entry in journal.cut_off()] == ["job-1"]


async def test_the_dispatcher_forgets_a_job_that_ended_and_keeps_one_cut_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = asyncio.Event()

    class Slow:
        async def run(self, ctx) -> dict:
            started.set()
            await asyncio.sleep(60)
            return {}

    class Quick:
        async def run(self, ctx) -> dict:
            return {}

    monkeypatch.setattr(dispatcher_module, "JOBS", {"slow": Slow, "quick": Quick})
    sdk = SimpleNamespace(config=SimpleNamespace(data_dir=tmp_path))
    dispatcher = WorkflowDispatcher(cast("DooServiceSDK", sdk))
    reports = Reports()

    async def progress(job_id: str, stage: str, pct: int) -> None:
        pass

    await dispatcher.run("job-1", "quick", {}, progress, reports.on_completed, reports.on_failed)
    slow = asyncio.create_task(dispatcher.run("job-2", "slow", {}, progress, reports.on_completed, reports.on_failed))
    await started.wait()
    assert dispatcher.running == {"job-2": "slow"}
    slow.cancel()
    with pytest.raises(asyncio.CancelledError):
        await slow
    assert dispatcher.running == {}
    assert [entry.job_id for entry in dispatcher.journal.cut_off()] == ["job-2"]
