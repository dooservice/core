from __future__ import annotations

from .handlers.backup import BackupCreate, BackupMultipartComplete, BackupRestore, BackupRetention
from .handlers.cases import CaseTurnJob, ScriptDraftJob
from .handlers.configuration import ConfigDiffJob, ConfigSnapshotJob, ScriptRunJob
from .handlers.console import ConsoleClose, ConsoleOpen
from .handlers.credentials import NatsCredentialsSet
from .handlers.deployment import EnvRollback, QueryDeployments
from .handlers.domain import DomainRemove, DomainSet, DomainVerify
from .handlers.env import (
    BackupPolicyUpdate,
    EnvClone,
    EnvDelete,
    EnvProvision,
    EnvRebuild,
    EnvStart,
    EnvStop,
    WorkersUpdate,
)
from .handlers.git import (
    GitPull,
    ProjectKeySetup,
    RepoProbeJob,
    SubmoduleKeyDelete,
    SubmoduleKeySetup,
    SubmoduleSync,
)
from .handlers.health import QueryDatabaseHealth
from .handlers.logs import EnvLogs
from .handlers.passes import ConfigSweepJob, PassApplyJob, PassRehearseJob
from .handlers.project import ProjectCreate, ProjectDelete, QueryBackups, QueryEnvironments, QueryProjects
from .handlers.proxy import ProxyCertificate, ProxyCertificateRequest, ProxyConfigure
from .handlers.tunnel import QueryTunnel, TunnelConnect, TunnelDisconnect, TunnelKey

JOBS: dict[str, type] = {
    "project.create":      ProjectCreate,
    "project.delete":      ProjectDelete,
    "query.projects":      QueryProjects,
    "query.environments":  QueryEnvironments,
    "query.backups":       QueryBackups,
    "query.db_health":     QueryDatabaseHealth,
    "env.provision":       EnvProvision,
    "env.clone":           EnvClone,
    "env.start":           EnvStart,
    "env.stop":            EnvStop,
    "env.delete":          EnvDelete,
    "env.update_workers":  WorkersUpdate,
    "env.update_backup_policy": BackupPolicyUpdate,
    "env.rebuild":         EnvRebuild,
    "env.rollback":        EnvRollback,
    "env.logs":            EnvLogs,
    "case.turn":           CaseTurnJob,
    "script.draft":        ScriptDraftJob,
    "config.snapshot":     ConfigSnapshotJob,
    "config.diff":         ConfigDiffJob,
    "config.sweep":        ConfigSweepJob,
    "pass.rehearse":       PassRehearseJob,
    "pass.apply":          PassApplyJob,
    "tests.run":           ScriptRunJob,
    "project_key.setup":    ProjectKeySetup,
    "submodule_key.setup":  SubmoduleKeySetup,
    "submodule_key.delete": SubmoduleKeyDelete,
    "submodule.sync":       SubmoduleSync,
    "repo.probe":           RepoProbeJob,
    "git.pull":            GitPull,
    "domain.set":          DomainSet,
    "domain.remove":       DomainRemove,
    "domain.verify":       DomainVerify,
    "backup.create":              BackupCreate,
    "backup.restore":             BackupRestore,
    "backup.retention":           BackupRetention,
    "backup.multipart.complete":  BackupMultipartComplete,
    "query.deployments":          QueryDeployments,
    "nats_credentials.set":       NatsCredentialsSet,
    "proxy.configure":            ProxyConfigure,
    "proxy.certificate_request":  ProxyCertificateRequest,
    "proxy.certificate":          ProxyCertificate,
    "console.open":               ConsoleOpen,
    "console.close":              ConsoleClose,
    "tunnel.key":                 TunnelKey,
    "tunnel.connect":             TunnelConnect,
    "tunnel.disconnect":          TunnelDisconnect,
    "query.tunnel":               QueryTunnel,
}
