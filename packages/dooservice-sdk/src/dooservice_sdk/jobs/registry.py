from __future__ import annotations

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
from .handlers.tunnel import QueryTunnel, TunnelConnect, TunnelDisconnect, TunnelKey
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
    "project.create": ProjectCreate,
    "project.delete": ProjectDelete,
    "query.environments": QueryEnvironments,
    "query.backups": QueryBackups,
    "query.db_health": QueryDatabaseHealth,
    "env.provision": EnvProvision,
    "env.clone": EnvClone,
    "env.start": EnvStart,
    "env.stop": EnvStop,
    "env.delete": EnvDelete,
    "env.update_workers": WorkersUpdate,
    "env.rebuild": EnvRebuild,
    "env.rollback": EnvRollback,
    "env.renew_image": EnvRenewImage,
    "agent.settings": AgentSettings,
    "env.logs": EnvLogs,
    "query.odoo": QueryOdoo,
    "workspace.open": WorkspaceOpen,
    "workspace.files": WorkspaceListFiles,
    "workspace.read": WorkspaceRead,
    "workspace.write": WorkspaceWrite,
    "workspace.diff": WorkspaceDiff,
    "workspace.publish": WorkspacePublish,
    "workspace.remove": WorkspaceRemove,
    "project_key.setup": ProjectKeySetup,
    "submodule_key.setup": SubmoduleKeySetup,
    "submodule_key.delete": SubmoduleKeyDelete,
    "submodule.sync": SubmoduleSync,
    "gitd.free_space": GitdFreeSpace,
    "collector.run": CollectorRun,
    "repo.branches": RepoBranches,
    "git.pull": GitPull,
    "domain.set": DomainSet,
    "domain.remove": DomainRemove,
    "domain.verify": DomainVerify,
    "backup.create": BackupCreate,
    "backup.restore": BackupRestore,
    "backup.retention": BackupRetention,
    "backup.verify": BackupVerify,
    "backup.export": BackupExport,
    "backup.multipart.complete": BackupMultipartComplete,
    "query.deployments": QueryDeployments,
    "nats_credentials.set": NatsCredentialsSet,
    "proxy.configure": ProxyConfigure,
    "proxy.certificate_request": ProxyCertificateRequest,
    "proxy.certificate": ProxyCertificate,
    "console.open": ConsoleOpen,
    "console.close": ConsoleClose,
    "console.allow_changes": ConsoleAllowChanges,
    "tunnel.key": TunnelKey,
    "tunnel.connect": TunnelConnect,
    "tunnel.disconnect": TunnelDisconnect,
    "query.tunnel": QueryTunnel,
}
