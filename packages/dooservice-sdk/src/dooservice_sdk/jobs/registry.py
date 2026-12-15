from __future__ import annotations

from dooservice_protocol import JobKind

from .handlers.backup import BackupCreate, BackupMultipartComplete, BackupRestore, BackupRetention
from .handlers.backup_export import BackupExport
from .handlers.backup_verify import BackupVerify
from .handlers.collector import CollectorRun
from .handlers.console import ConsoleAllowChanges, ConsoleClose, ConsoleOpen
from .handlers.credentials import NatsCredentialsSet
from .handlers.deployment import EnvRollback, QueryDeployments
from .handlers.domain import DomainRemove, DomainSet, DomainVerify
from .handlers.env import (
    EnvClone,
    EnvDelete,
    EnvProvision,
    EnvRebuild,
    EnvRestart,
    EnvStart,
    EnvStop,
    WorkersUpdate,
)
from .handlers.git import (
    GitdFreeSpace,
    GitPull,
    ProjectKeySetup,
    RepoBranches,
    SubmoduleKeyDelete,
    SubmoduleKeySetup,
    SubmoduleSync,
)
from .handlers.health import QueryDatabaseHealth
from .handlers.logs import EnvLogs
from .handlers.odoo import QueryOdoo
from .handlers.platform import AgentSettings, EnvRenewImage
from .handlers.project import ProjectCreate, ProjectDelete, QueryBackups, QueryEnvironments
from .handlers.proxy import ProxyCertificate, ProxyCertificateRequest, ProxyConfigure
from .handlers.workspace import (
    WorkspaceDiff,
    WorkspaceListFiles,
    WorkspaceOpen,
    WorkspacePublish,
    WorkspaceRead,
    WorkspaceRemove,
    WorkspaceWrite,
)

JOBS: dict[str, type] = {
    JobKind.PROJECT_CREATE: ProjectCreate,
    JobKind.PROJECT_DELETE: ProjectDelete,
    JobKind.QUERY_ENVIRONMENTS: QueryEnvironments,
    JobKind.QUERY_BACKUPS: QueryBackups,
    JobKind.QUERY_DB_HEALTH: QueryDatabaseHealth,
    JobKind.ENV_PROVISION: EnvProvision,
    JobKind.ENV_CLONE: EnvClone,
    JobKind.ENV_START: EnvStart,
    JobKind.ENV_STOP: EnvStop,
    JobKind.ENV_RESTART: EnvRestart,
    JobKind.ENV_DELETE: EnvDelete,
    JobKind.ENV_UPDATE_WORKERS: WorkersUpdate,
    JobKind.ENV_REBUILD: EnvRebuild,
    JobKind.ENV_ROLLBACK: EnvRollback,
    JobKind.ENV_RENEW_IMAGE: EnvRenewImage,
    JobKind.AGENT_SETTINGS: AgentSettings,
    JobKind.ENV_LOGS: EnvLogs,
    JobKind.QUERY_ODOO: QueryOdoo,
    JobKind.WORKSPACE_OPEN: WorkspaceOpen,
    JobKind.WORKSPACE_FILES: WorkspaceListFiles,
    JobKind.WORKSPACE_READ: WorkspaceRead,
    JobKind.WORKSPACE_WRITE: WorkspaceWrite,
    JobKind.WORKSPACE_DIFF: WorkspaceDiff,
    JobKind.WORKSPACE_PUBLISH: WorkspacePublish,
    JobKind.WORKSPACE_REMOVE: WorkspaceRemove,
    JobKind.PROJECT_KEY_SETUP: ProjectKeySetup,
    JobKind.SUBMODULE_KEY_SETUP: SubmoduleKeySetup,
    JobKind.SUBMODULE_KEY_DELETE: SubmoduleKeyDelete,
    JobKind.SUBMODULE_SYNC: SubmoduleSync,
    JobKind.GITD_FREE_SPACE: GitdFreeSpace,
    JobKind.COLLECTOR_RUN: CollectorRun,
    JobKind.REPO_BRANCHES: RepoBranches,
    JobKind.GIT_PULL: GitPull,
    JobKind.DOMAIN_SET: DomainSet,
    JobKind.DOMAIN_REMOVE: DomainRemove,
    JobKind.DOMAIN_VERIFY: DomainVerify,
    JobKind.BACKUP_CREATE: BackupCreate,
    JobKind.BACKUP_RESTORE: BackupRestore,
    JobKind.BACKUP_RETENTION: BackupRetention,
    JobKind.BACKUP_VERIFY: BackupVerify,
    JobKind.BACKUP_EXPORT: BackupExport,
    JobKind.BACKUP_MULTIPART_COMPLETE: BackupMultipartComplete,
    JobKind.QUERY_DEPLOYMENTS: QueryDeployments,
    JobKind.NATS_CREDENTIALS_SET: NatsCredentialsSet,
    JobKind.PROXY_CONFIGURE: ProxyConfigure,
    JobKind.PROXY_CERTIFICATE_REQUEST: ProxyCertificateRequest,
    JobKind.PROXY_CERTIFICATE: ProxyCertificate,
    JobKind.CONSOLE_OPEN: ConsoleOpen,
    JobKind.CONSOLE_CLOSE: ConsoleClose,
    JobKind.CONSOLE_ALLOW_CHANGES: ConsoleAllowChanges,
}
