"""What an agent answers to the queries the orchestrator passes on from the panel.

Read tolerantly on purpose: fields an agent adds later are ignored, and fields an older
agent never sent take their default, so every agent of the fleet decodes into the same
shape. What the panel must never see is simply not declared here: an environment's
database and Odoo admin passwords, and a deployment's configuration snapshot, are
dropped by decoding.
"""

from __future__ import annotations

from datetime import datetime
import uuid

import msgspec

from .vocabulary import (
    BackupSource,
    BackupState,
    BackupType,
    DeploymentState,
    DomainState,
    EnvironmentMode,
    EnvironmentState,
    LifecycleState,
    StorageType,
)


class ListedCustomDomain(msgspec.Struct):
    domain: str
    status: DomainState = DomainState.PENDING
    expected_target: str = ""
    verification_error: str | None = None
    created_at: datetime | None = None
    verified_at: datetime | None = None
    last_checked_at: datetime | None = None


class ListedEnvironmentConfig(msgspec.Struct):
    primary_domain: str = ""
    custom_domain: ListedCustomDomain | None = None
    base_workers: int = 0
    extra_workers: int = 0
    timezone: str = ""
    language: str = ""
    admin_email: str = ""
    auto_backup_enabled: bool = True


class ListedEnvironment(msgspec.Struct):
    id: uuid.UUID
    name: str = ""
    project_id: uuid.UUID | None = None
    mode: EnvironmentMode = EnvironmentMode.DEVELOPMENT
    branch: str | None = None
    commit: str | None = None
    runtime_state: EnvironmentState = EnvironmentState.PROVISIONING
    lifecycle_state: LifecycleState = LifecycleState.ACTIVE
    odoo_version: str = ""
    has_repository: bool = False
    config: ListedEnvironmentConfig = msgspec.field(default_factory=ListedEnvironmentConfig)
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def production(self) -> bool:
        return self.mode == EnvironmentMode.PRODUCTION


class EnvironmentsReply(msgspec.Struct):
    """`query.environments`."""

    environments: list[ListedEnvironment] = msgspec.field(default_factory=list)

    def find(self, environment_id: str) -> ListedEnvironment | None:
        return next((each for each in self.environments if str(each.id) == environment_id), None)

    def production(self) -> ListedEnvironment | None:
        return next((each for each in self.environments if each.production), None)


class ListedBackup(msgspec.Struct):
    """`kept_as` names why the retention keeps it; `on_server`, whether its file is on the
    server. Both are absent from agents older than them."""

    id: uuid.UUID
    environment_id: uuid.UUID | None = None
    environment_name: str = ""
    project_name: str = ""
    backup_type: BackupType = BackupType.FULL
    storage_type: StorageType = StorageType.LOCAL
    filename: str = ""
    size_bytes: int = 0
    description: str = ""
    status: BackupState = BackupState.COMPLETED
    source: BackupSource = BackupSource.MANUAL
    created_at: str = ""
    sha256: str = ""
    kept_as: list[str] = msgspec.field(default_factory=list)
    on_server: bool | None = None


class BackupsReply(msgspec.Struct):
    """`query.backups`, newest first."""

    backups: list[ListedBackup] = msgspec.field(default_factory=list)


class ListedDeployment(msgspec.Struct):
    id: uuid.UUID
    environment_id: uuid.UUID | None = None
    revision: int = 0
    triggered_by: str = ""
    commit_before: str | None = None
    commit_after: str | None = None
    branch: str | None = None
    backup_id: uuid.UUID | None = None
    status: DeploymentState = DeploymentState.SUCCESS
    created_at: str = ""

    @property
    def commit_sha(self) -> str:
        """The commit it left the environment on, or the one it started from."""
        return self.commit_after or self.commit_before or ""


class DeploymentsReply(msgspec.Struct):
    """`query.deployments`, newest first."""

    deployments: list[ListedDeployment] = msgspec.field(default_factory=list)


class WorkspaceReply(msgspec.Struct):
    """`workspace.*`: what the operation answered."""

    answer: dict = msgspec.field(default_factory=dict)


class OdooReply(msgspec.Struct):
    """`query.odoo`: what Odoo answered. A refusal of Odoo's own (`pending`, `not_authorized`,
    `blocked`, `refused`, `failed`) comes back with `ok` false, its `code` and `error`."""

    ok: bool = True
    answer: dict = msgspec.field(default_factory=dict)
    code: str = ""
    error: str = ""


class LogsReply(msgspec.Struct):
    """`env.logs`."""

    logs: str = ""
    lines: int = 0


class DomainSetReply(msgspec.Struct):
    """`domain.set`."""

    custom_domain: ListedCustomDomain | None = None


class DomainRemoveReply(msgspec.Struct):
    """`domain.remove`."""

    removed: bool = False


class DomainVerifyReply(msgspec.Struct):
    """`domain.verify`: `verified` says the environment has a custom domain to check."""

    verified: bool = False
    custom_domain: ListedCustomDomain | None = None
