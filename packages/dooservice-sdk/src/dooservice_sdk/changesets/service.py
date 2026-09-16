"""Rehearsing a change set, and carrying an approved one out on production.

A rehearsal runs the steps on a development environment and reports what each one found
and left. It is never run on production, whatever the orchestrator asks: the agent knows
which environment is which, and a rehearsal that wrote to production would make the
approval that follows it meaningless.

Applying is the only path that writes to production, and it keeps an order that exists
to make being wrong recoverable:

1. back production up;
2. read what each step would find there, and compare it with what the rehearsal found —
   if production has moved since, stop before writing anything, because the person
   approved a diff that is no longer the one that would happen;
3. carry the same steps out;
4. if any step fails, restore the backup, so production is left as it was rather than
   half changed.

Installing modules changes the registry the running server loaded, so an environment
that had modules installed is restarted afterwards, rehearsal or not: otherwise the
person opening it would not see what the set just did.
"""

from __future__ import annotations

from datetime import UTC, datetime
import logging
from uuid import UUID

from dooservice_models.backup import BackupSource
from dooservice_models.environment import Environment, EnvironmentMode

from ..backup.service import BackupService
from ..environments.service import EnvironmentService
from ..errors import ChangeSetOnProductionError
from ..projects.service import ProjectService
from .executor import ChangeSetExecutor

log = logging.getLogger(__name__)


class Drift:
    """Whether production still looks the way the rehearsal found it."""

    @staticmethod
    def between(inspected: list[dict], rehearsed: list[dict]) -> str:
        found = {step["position"]: step.get("before") for step in rehearsed}
        for step in inspected:
            if not step.get("ok"):
                return f"step {step['position']} cannot be read on this environment: {step.get('detail', '')}"
            expected = found.get(step["position"])
            if expected is not None and step.get("before") != expected:
                return (
                    f"step {step['position']} would find {step.get('before')} here, "
                    f"but the rehearsal found {expected}: rehearse it again"
                )
        return ""


class ChangeSetService:
    def __init__(
        self,
        executor: ChangeSetExecutor,
        environments: EnvironmentService,
        projects: ProjectService,
        backups: BackupService,
    ) -> None:
        self.executor = executor
        self.environments = environments
        self.projects = projects
        self.backups = backups

    async def rehearse(self, environment_id: str, steps: list[dict], checks: list[str]) -> dict:
        environment = await self.environments.get(UUID(environment_id))
        if environment.mode is EnvironmentMode.PRODUCTION:
            raise ChangeSetOnProductionError
        result = await self.executor.run(environment, "rehearse", steps)
        await self.reload_if_needed(environment, result)
        return {
            "rehearsal": {
                "environment_id": environment_id,
                "ran_at": datetime.now(UTC).isoformat(),
                "ok": result.get("ok", False),
                "steps": result.get("steps", []),
                "checks": checks,
                "detail": self.first_failure(result),
            }
        }

    async def apply(self, environment_id: str, steps: list[dict], rehearsal: dict) -> dict:
        environment = await self.environments.get(UUID(environment_id))
        project = await self.projects.get_by_id(environment.project_id)
        backup = await self.backups.create(
            environment,
            project.name,
            description="before applying a change set",
            source=BackupSource.PRE_DEPLOY,
        )
        backup_id = str(backup.id)

        inspected = await self.executor.run(environment, "inspect", steps)
        drift = Drift.between(inspected.get("steps", []), rehearsal.get("steps", []))
        if drift:
            return {"ok": False, "rolled_back": False, "backup_id": backup_id, "steps": [], "detail": drift}

        result = await self.executor.run(environment, "apply", steps)
        if not result.get("ok"):
            await self.backups.restore(backup, environment)
            await self.reload_if_needed(environment, {"installed_modules": True})
            return {
                "ok": False,
                "rolled_back": True,
                "backup_id": backup_id,
                "steps": result.get("steps", []),
                "detail": self.first_failure(result),
            }
        await self.reload_if_needed(environment, result)
        return {
            "ok": True,
            "rolled_back": False,
            "backup_id": backup_id,
            "steps": result.get("steps", []),
            "detail": "",
        }

    async def reload_if_needed(self, environment: Environment, result: dict) -> None:
        if not result.get("installed_modules"):
            return
        try:
            await self.environments.stop(environment.id)
            await self.environments.start(environment.id)
        except Exception:
            log.warning("could not restart %s after its modules changed", environment.id, exc_info=True)

    @staticmethod
    def first_failure(result: dict) -> str:
        failed = next((step for step in result.get("steps", []) if not step.get("ok")), None)
        return f"step {failed['position']}: {failed.get('detail', '')}"[:500] if failed else ""
