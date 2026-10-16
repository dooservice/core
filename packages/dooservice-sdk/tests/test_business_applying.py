"""business.apply: guard, backup, apply, verify, read again; and undo down the same path."""

from __future__ import annotations

from pathlib import Path
import uuid

from dooservice_models import Backup, BackupSource, BackupStatus, BackupType, Environment, StorageType
from dooservice_protocol import ApplyArgs, ConfigStep, ExpectedConfig, UndoArgs
from dooservice_sdk.business.applying import BusinessApplying
from dooservice_sdk.business.service import BusinessService
from dooservice_sdk.errors import BackupFailedError

from .business_checkout import PROJECT, Checkout
from .fake_bridge import FakeBridge, FakeBridges
from .offline_docker import OfflineDocker


class LocatedService(BusinessService):
    def __init__(self, tmp_path: Path) -> None:
        super().__init__(OfflineDocker(), tmp_path)
        self.environment = Checkout.make(tmp_path)
        self.refreshed: list[str] = []

    async def located(self, environment_id: str) -> tuple[Environment, str]:  # type: ignore[override]
        return self.environment, PROJECT

    async def refresh(self, project_name: str, environment: Environment, reason: str):  # type: ignore[override]
        self.refreshed.append(reason)


class Backups:
    def __init__(self, failing: bool = False) -> None:
        self.failing = failing
        self.taken: list[tuple[str, str]] = []

    async def create(self, environment: Environment, project_name: str, *, backup_type, description, source) -> Backup:
        if self.failing:
            raise BackupFailedError("no room")
        self.taken.append((str(backup_type), description))
        return Backup(
            id=uuid.UUID(int=9),
            environment_id=environment.id,
            environment_name=environment.name,
            project_name=project_name,
            backup_type=BackupType.DATABASE,
            storage_type=StorageType.LOCAL,
            filename="x.zip",
            size_bytes=1,
            status=BackupStatus.COMPLETED,
            source=BackupSource.MANUAL,
        )


def plan() -> list[ConfigStep]:
    create = ConfigStep(1, "create", "payment_term", "30 days", {"note": "net 30"})
    create.inverse = ConfigStep(1, "archive", "payment_term", "30 days")
    return [create]


def peeks(found: bool, note: str = "net 30") -> dict:
    return {"peek": {"found": found, "values": {"note": note, "active": True}}}


async def test_an_approved_change_is_guarded_backed_up_applied_verified_and_read_again(tmp_path: Path) -> None:
    service, backups = LocatedService(tmp_path), Backups()
    bridge = FakeBridge({**peeks(True), "create": {"id": 4}})
    bridges = FakeBridges(bridge)
    expected = [ExpectedConfig("payment_term", "30 days", {"note": "net 30"})]

    result = await BusinessApplying(service, bridges, backups).apply(ApplyArgs("e", plan(), expected))

    assert (result.checked, result.backup_ref, result.applied, result.verified) == (
        True,
        str(uuid.UUID(int=9)),
        True,
        True,
    )
    assert [mode for mode, _ in bridges.opened] == ["read", "apply", "read"]
    assert backups.taken == [("database", "before an approved change")]
    assert bridge.asked("create") == [
        {"model": "account.payment.term", "values": {"name": "30 days", "note": "net 30"}}
    ]
    assert service.refreshed == ["change"]


async def test_production_that_moved_since_the_rehearsal_is_not_touched(tmp_path: Path) -> None:
    service, backups = LocatedService(tmp_path), Backups()
    bridges = FakeBridges(FakeBridge(peeks(False)))
    expected = [ExpectedConfig("payment_term", "30 days", {"note": "net 30"})]

    result = await BusinessApplying(service, bridges, backups).apply(ApplyArgs("e", plan(), expected))

    assert result.checked is False
    assert result.detail == "production moved since the rehearsal: payment_term «30 days» is no longer there"
    assert backups.taken == []
    assert [mode for mode, _ in bridges.opened] == ["read"]


async def test_a_blocked_step_or_a_failed_backup_applies_nothing(tmp_path: Path) -> None:
    service = LocatedService(tmp_path)
    blocked = plan()
    blocked[0].blocked_reason = "already exists"
    stopped = await BusinessApplying(service, FakeBridges(), Backups()).apply(ApplyArgs("e", blocked))
    assert (stopped.checked, stopped.applied) == (False, False)

    bridges = FakeBridges(FakeBridge(peeks(True)))
    unsaved = await BusinessApplying(service, bridges, Backups(failing=True)).apply(ApplyArgs("e", plan()))
    assert (unsaved.checked, unsaved.backup_ref, unsaved.applied) == (True, None, False)
    assert "no backup, nothing applied" in unsaved.detail
    assert [mode for mode, _ in bridges.opened] == ["read"]


async def test_a_step_the_bridge_refuses_names_itself_and_stops(tmp_path: Path) -> None:
    bridge = FakeBridge(peeks(True))
    bridge.fail("create", "odoo_error", "a term needs lines")

    result = await BusinessApplying(LocatedService(tmp_path), FakeBridges(bridge), Backups()).apply(
        ApplyArgs("e", plan())
    )

    assert (result.applied, result.failed_step) == (False, 1)
    assert "a term needs lines" in result.detail


async def test_undo_applies_the_inverses_newest_first(tmp_path: Path) -> None:
    service = LocatedService(tmp_path)
    bridge = FakeBridge({"peek": {"found": True, "values": {"active": False}}})
    second = ConfigStep(
        2, "archive", "pricelist", "Old list", inverse=ConfigStep(2, "restore", "pricelist", "Old list")
    )

    result = await BusinessApplying(service, FakeBridges(bridge), Backups()).undo(UndoArgs("e", [*plan(), second]))

    assert [verb for verb, _ in bridge.calls if verb in ("restore", "archive")] == ["restore", "archive"]
    assert (result.applied, result.verified) == (True, False), "the restored pricelist reads back archived"
    assert result.failed_step == 1
