"""Rehearsing and applying change sets on a server.

The steps themselves are carried out by Odoo, and that part is proved against a real
Odoo in the case runner's end-to-end run. What is pinned here is the order around them,
because every piece of it is what makes a mistake recoverable: nothing is rehearsed on
production, production is backed up before anything, a production that moved since the
rehearsal is not written to, and a step that fails puts the backup back.
"""

from __future__ import annotations

from types import SimpleNamespace
import uuid

import pytest

from dooservice_models.backup import BackupSource
from dooservice_models.environment import EnvironmentMode
from dooservice_sdk.changesets.service import ChangeSetService, Drift
from dooservice_sdk.errors import ChangeSetOnProductionError

STEPS = [
    {"area": "modules", "operation": "install_modules", "target": "purchase", "payload": {"modules": ["purchase"]}},
    {"area": "data", "operation": "update_record", "target": "Bodega Sur",
     "payload": {"model": "res.partner", "key": {"ref": "SUP-001"}, "values": {"city": "Lima"}}},
]
REHEARSAL = {
    "ok": True,
    "steps": [
        {"position": 1, "ok": True, "before": {"purchase": "uninstalled"}, "after": {"purchase": "installed"}},
        {"position": 2, "ok": True, "before": {"city": False}, "after": {"city": "Lima"}},
    ],
}


class FakeExecutor:
    def __init__(self, answers: dict[str, dict]) -> None:
        self.answers = answers
        self.runs: list[str] = []

    async def run(self, environment, mode: str, steps: list[dict]) -> dict:
        self.runs.append(mode)
        return self.answers[mode]


class FakeEnvironments:
    def __init__(self, mode: EnvironmentMode) -> None:
        self.environment = SimpleNamespace(id=uuid.uuid4(), project_id=uuid.uuid4(), mode=mode)
        self.restarts = 0

    async def get(self, environment_id):
        return self.environment

    async def stop(self, environment_id) -> None:
        self.restarts += 1

    async def start(self, environment_id) -> None:
        return None


class FakeProjects:
    async def get_by_id(self, project_id):
        return SimpleNamespace(name="acme")


class FakeBackups:
    def __init__(self) -> None:
        self.created: list[dict] = []
        self.restored: list[str] = []

    async def create(self, environment, project_name, *, description="", source=BackupSource.MANUAL, **_):
        backup = SimpleNamespace(id=uuid.uuid4(), source=source)
        self.created.append({"project": project_name, "source": source})
        return backup

    async def restore(self, backup, environment) -> None:
        self.restored.append(str(backup.id))


def service(mode: EnvironmentMode, answers: dict[str, dict]):
    executor = FakeExecutor(answers)
    environments = FakeEnvironments(mode)
    backups = FakeBackups()
    return ChangeSetService(executor, environments, FakeProjects(), backups), executor, environments, backups  # type: ignore[arg-type]


class TestRehearsing:
    async def test_it_is_never_run_on_production(self) -> None:
        """The agent knows which environment is which: whatever it is asked, a rehearsal
        that wrote to production would make the approval after it meaningless."""
        changes, executor, _, _ = service(EnvironmentMode.PRODUCTION, {"rehearse": REHEARSAL})

        with pytest.raises(ChangeSetOnProductionError):
            await changes.rehearse(str(uuid.uuid4()), STEPS, [])

        assert executor.runs == []

    async def test_it_reports_what_each_step_found_and_left(self) -> None:
        changes, _, _, _ = service(EnvironmentMode.DEVELOPMENT, {"rehearse": REHEARSAL})
        environment_id = str(uuid.uuid4())

        reply = await changes.rehearse(environment_id, STEPS, ["Se puede comprar"])

        rehearsal = reply["rehearsal"]
        assert rehearsal["ok"] is True
        assert rehearsal["environment_id"] == environment_id
        assert rehearsal["steps"][1]["after"] == {"city": "Lima"}
        assert rehearsal["checks"] == ["Se puede comprar"]
        assert rehearsal["ran_at"]

    async def test_a_failure_is_named_by_its_step(self) -> None:
        failed = {"ok": False, "steps": [
            {"position": 1, "ok": True},
            {"position": 2, "ok": False, "detail": "no res.partner matches {'ref': 'SUP-001'}"},
        ]}
        changes, _, _, _ = service(EnvironmentMode.DEVELOPMENT, {"rehearse": failed})

        reply = await changes.rehearse(str(uuid.uuid4()), STEPS, [])

        assert reply["rehearsal"]["ok"] is False
        assert reply["rehearsal"]["detail"] == "step 2: no res.partner matches {'ref': 'SUP-001'}"

    async def test_installing_modules_restarts_the_environment(self) -> None:
        """Otherwise the running server keeps the registry it loaded before, and the
        person opening it would not see what the set just did."""
        installed = {**REHEARSAL, "installed_modules": True}
        changes, _, environments, _ = service(EnvironmentMode.DEVELOPMENT, {"rehearse": installed})

        await changes.rehearse(str(uuid.uuid4()), STEPS, [])

        assert environments.restarts == 1


class TestApplying:
    async def test_production_is_backed_up_before_anything_else(self) -> None:
        inspected = {"ok": True, "steps": [
            {"position": 1, "ok": True, "before": {"purchase": "uninstalled"}},
            {"position": 2, "ok": True, "before": {"city": False}},
        ]}
        applied = {"ok": True, "steps": REHEARSAL["steps"], "installed_modules": True}
        changes, executor, environments, backups = service(
            EnvironmentMode.PRODUCTION, {"inspect": inspected, "apply": applied}
        )

        reply = await changes.apply(str(uuid.uuid4()), STEPS, REHEARSAL)

        assert backups.created == [{"project": "acme", "source": BackupSource.PRE_DEPLOY}]
        assert executor.runs == ["inspect", "apply"]
        assert reply["ok"] is True
        assert reply["rolled_back"] is False
        assert reply["backup_id"]
        assert backups.restored == []
        assert environments.restarts == 1

    async def test_production_that_moved_since_the_rehearsal_is_not_written_to(self) -> None:
        """The person approved a diff. If production would now produce a different one,
        applying it anyway is applying something nobody saw."""
        moved = {"ok": True, "steps": [
            {"position": 1, "ok": True, "before": {"purchase": "uninstalled"}},
            {"position": 2, "ok": True, "before": {"city": "Arequipa"}},
        ]}
        changes, executor, _, backups = service(EnvironmentMode.PRODUCTION, {"inspect": moved})

        reply = await changes.apply(str(uuid.uuid4()), STEPS, REHEARSAL)

        assert executor.runs == ["inspect"]
        assert reply["ok"] is False
        assert reply["rolled_back"] is False
        assert "step 2" in reply["detail"]
        assert "rehearse it again" in reply["detail"]
        assert backups.restored == []

    async def test_a_step_that_fails_puts_the_backup_back(self) -> None:
        inspected = {"ok": True, "steps": [
            {"position": 1, "ok": True, "before": {"purchase": "uninstalled"}},
            {"position": 2, "ok": True, "before": {"city": False}},
        ]}
        failed = {"ok": False, "steps": [
            {"position": 1, "ok": True},
            {"position": 2, "ok": False, "detail": "ValidationError: city is locked"},
        ]}
        changes, _, _, backups = service(EnvironmentMode.PRODUCTION, {"inspect": inspected, "apply": failed})

        reply = await changes.apply(str(uuid.uuid4()), STEPS, REHEARSAL)

        assert reply["ok"] is False
        assert reply["rolled_back"] is True
        assert backups.restored == [reply["backup_id"]]
        assert reply["detail"] == "step 2: ValidationError: city is locked"


class TestDrift:
    def test_identical_findings_are_no_drift(self) -> None:
        assert Drift.between(REHEARSAL["steps"], REHEARSAL["steps"]) == ""

    def test_a_step_that_cannot_be_read_is_drift(self) -> None:
        unreadable = [{"position": 1, "ok": False, "detail": "no res.partner matches"}]

        assert "cannot be read" in Drift.between(unreadable, REHEARSAL["steps"])
