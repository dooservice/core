from __future__ import annotations

from uuid import UUID

import msgspec

from dooservice_db_agent.repositories import BackupRepository
from dooservice_models import BackupType
from dooservice_protocol import (
    BackupCreateArgs,
    BackupMultipartCompleteArgs,
    BackupRestoreArgs,
    BackupRetentionArgs,
)

from ..context import JobContext


class BackupCreate:
    async def run(self, ctx: JobContext) -> dict:
        args    = msgspec.convert(ctx.args, BackupCreateArgs)
        env     = await ctx.sdk.environments.get(UUID(args.environment_id))
        project = await ctx.sdk.projects.get_by_id(env.project_id)
        backup  = await ctx.sdk.backups.create(
            env, project.name,
            backup_type=BackupType(args.backup_type),
            description=args.description,
        )
        return {
            "backup_id":    str(backup.id),
            "filename":     backup.filename,
            "size_bytes":   backup.size_bytes,
            "storage_type": backup.storage_type.value,
        }


class BackupRestore:
    async def run(self, ctx: JobContext) -> dict:
        async with ctx.changing_code(ctx.args["environment_id"]):
            return await self.perform(ctx)

    async def perform(self, ctx: JobContext) -> dict:
        args    = msgspec.convert(ctx.args, BackupRestoreArgs)
        env     = await ctx.sdk.environments.get(UUID(args.environment_id))
        project = await ctx.sdk.projects.get_by_id(env.project_id)
        backup  = await ctx.sdk.backups.get(UUID(args.backup_id))
        await ctx.progress("Taking a backup of the environment as it is", 10)
        safety  = await ctx.sdk.backups.restore(backup, env, project.name)
        return {
            "restored":         True,
            "backup_id":        args.backup_id,
            "safety_backup_id": str(safety.id) if safety else None,
        }


class BackupMultipartComplete:
    """Records a backup a browser uploaded.

    Signing the upload and closing it are the orchestrator's now — it holds the
    credentials. What is left here is the row, which belongs on this side because this
    is where every other backup of this environment is listed.
    """

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, BackupMultipartCompleteArgs)
        environment = await ctx.sdk.environments.get(UUID(args.environment_id))
        project = await ctx.sdk.projects.get_by_id(environment.project_id)
        backup = await ctx.sdk.backups.register_uploaded(
            environment, project.name, args.object_key, args.file_size, args.description, args.backup_id
        )
        return {
            "backup_id":    str(backup.id),
            "filename":     backup.filename,
            "size_bytes":   backup.size_bytes,
            "storage_type": backup.storage_type.value,
        }


class BackupRetention:
    """Apply the retention policy to one environment, or say what it would apply.

    Runs after every scheduled backup on its own; this is the way to reach an
    environment that has not taken one yet, or a fleet that predates the policy.
    """

    async def run(self, ctx: JobContext) -> dict:
        args = msgspec.convert(ctx.args, BackupRetentionArgs)
        env_id = UUID(args.environment_id)
        environment = await ctx.sdk.environments.get(env_id)
        project = await ctx.sdk.projects.get_by_id(environment.project_id)
        going = await ctx.sdk.backups.apply_retention(
            env_id, project.name, dry_run=args.dry_run, latest_only=args.latest_only
        )
        forgotten = 0
        if args.forget_history:
            forgotten = (
                await BackupRepository.finished(env_id) + len(going)
                if args.dry_run
                else await BackupRepository.forget_finished(env_id)
            )
        return {
            "dry_run": args.dry_run,
            "latest_only": args.latest_only,
            "forgotten": forgotten,
            "retired": len(going),
            "bytes": sum(backup.size_bytes for backup in going),
            "backups": [
                {"id": str(backup.id), "created_at": backup.created_at, "source": backup.source.value}
                for backup in going
            ],
        }
