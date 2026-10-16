"""An approved change applied to production: guard, backup, apply, verify, read again.

Nothing is applied while production differs from what the rehearsal saw, while a step is
blocked, or without a backup first. The backup is the platform's own, taken through the
backup service as any other, so it is listed, kept and restored like the rest. Undoing a
change applies the inverses, newest first, down the same path without the guard.
"""

from __future__ import annotations

import logging
from typing import Protocol

from dooservice_models import Backup, BackupSource, BackupType, Environment
from dooservice_protocol import ApplyArgs, ApplyResult, ConfigStep, UndoArgs

from ..bridge import BridgeMode
from ..errors import BackupFailedError
from .bridges import BridgeOpener
from .config_applier import ConfigApplier
from .errors import StepBlockedError
from .guard import ProductionGuard
from .service import BusinessService
from .verifier import Verifier

log = logging.getLogger(__name__)


class BackupTaker(Protocol):
    async def create(
        self,
        environment: Environment,
        project_name: str,
        *,
        backup_type: BackupType,
        description: str,
        source: BackupSource,
    ) -> Backup: ...


class BusinessApplying:
    def __init__(self, service: BusinessService, bridges: BridgeOpener, backups: BackupTaker) -> None:
        self.service = service
        self.bridges = bridges
        self.backups = backups

    async def apply(self, args: ApplyArgs) -> ApplyResult:
        environment, project = await self.service.located(args.environment)
        blocked = [step for step in args.plan if step.blocked_reason]
        if blocked:
            return ApplyResult(checked=False, detail=f"step {blocked[0].order} is blocked: {blocked[0].blocked_reason}")
        async with self.bridges.open(environment, project, BridgeMode.READ) as session:
            mismatches = await ProductionGuard(session).check(args.expected)
        if mismatches:
            return ApplyResult(checked=False, detail="production moved since the rehearsal: " + "; ".join(mismatches))
        return await self.applied(environment, project, args.plan, "before an approved change")

    async def undo(self, args: UndoArgs) -> ApplyResult:
        environment, project = await self.service.located(args.environment)
        inverses = [step.inverse for step in sorted(args.plan, key=lambda step: -step.order) if step.inverse]
        for order, step in enumerate(inverses, start=1):
            step.order = order
        return await self.applied(environment, project, inverses, "before undoing a change")

    async def applied(self, environment: Environment, project: str, steps: list[ConfigStep], why: str) -> ApplyResult:
        try:
            backup = await self.backups.create(
                environment, project, backup_type=BackupType.DATABASE, description=why, source=BackupSource.MANUAL
            )
        except BackupFailedError as error:
            return ApplyResult(checked=True, backup_ref=None, detail=f"no backup, nothing applied: {error}")
        result = ApplyResult(checked=True, backup_ref=str(backup.id))
        async with self.bridges.open(environment, project, BridgeMode.APPLY) as session:
            try:
                await ConfigApplier(session).apply(steps)
            except StepBlockedError as error:
                return ApplyResult(
                    checked=True, backup_ref=result.backup_ref, failed_step=error.order, detail=str(error)
                )
        result.applied = True
        async with self.bridges.open(environment, project, BridgeMode.READ) as session:
            verification = await Verifier(session).verify(steps)
        result.verified, result.failed_step, result.detail = (
            verification.verified,
            verification.failed_step,
            verification.detail,
        )
        try:
            await self.service.refresh(project, environment, "change")
        except Exception:
            log.warning("the production of %s could not be read after the change", project, exc_info=True)
        return result
