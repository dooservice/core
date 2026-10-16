from __future__ import annotations

from .handlers.backup import BackupCreate, BackupMultipartComplete, BackupRestore, BackupRetention
from .handlers.backup_verify import BackupVerify
from .handlers.business_ai import (
    BusinessAnswer,
    BusinessCases,
    BusinessClassify,
    BusinessCompare,
    BusinessInterview,
    BusinessPlan,
    BusinessPropose,
    BusinessTemplate,
    BusinessUnderstand,
)
from .handlers.business_platform import BusinessApply, BusinessConfigure, BusinessRun, BusinessUndo
from .handlers.business_reading import BusinessRead
from .handlers.code import CodePublish
from .handlers.collector import CollectorRun
from .handlers.console import ConsoleAllowChanges, ConsoleClose, ConsoleOpen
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
from .handlers.platform import AgentSettings, EnvRenewImage
from .handlers.project import ProjectCreate, ProjectDelete, QueryBackups, QueryEnvironments, QueryProjects
from .handlers.proxy import ProxyCertificate, ProxyCertificateRequest, ProxyConfigure
from .handlers.tunnel import QueryTunnel, TunnelConnect, TunnelDisconnect, TunnelKey

JOBS: dict[str, type] = {
    "project.create": ProjectCreate,
    "project.delete": ProjectDelete,
    "query.projects": QueryProjects,
    "query.environments": QueryEnvironments,
    "query.backups": QueryBackups,
    "query.db_health": QueryDatabaseHealth,
    "env.provision": EnvProvision,
    "env.clone": EnvClone,
    "env.start": EnvStart,
    "env.stop": EnvStop,
    "env.delete": EnvDelete,
    "env.update_workers": WorkersUpdate,
    "env.update_backup_policy": BackupPolicyUpdate,
    "env.rebuild": EnvRebuild,
    "env.rollback": EnvRollback,
    "env.renew_image": EnvRenewImage,
    "agent.settings": AgentSettings,
    "env.logs": EnvLogs,
    "project_key.setup": ProjectKeySetup,
    "submodule_key.setup": SubmoduleKeySetup,
    "submodule_key.delete": SubmoduleKeyDelete,
    "submodule.sync": SubmoduleSync,
    "code.publish": CodePublish,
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
    "backup.multipart.complete": BackupMultipartComplete,
    "query.deployments": QueryDeployments,
    "nats_credentials.set": NatsCredentialsSet,
    "proxy.configure": ProxyConfigure,
    "proxy.certificate_request": ProxyCertificateRequest,
    "proxy.certificate": ProxyCertificate,
    "console.open": ConsoleOpen,
    "business.read": BusinessRead,
    "business.propose": BusinessPropose,
    "business.cases": BusinessCases,
    "business.run": BusinessRun,
    "business.classify": BusinessClassify,
    "business.answer": BusinessAnswer,
    "business.understand": BusinessUnderstand,
    "business.plan": BusinessPlan,
    "business.apply": BusinessApply,
    "business.undo": BusinessUndo,
    "business.interview": BusinessInterview,
    "business.template": BusinessTemplate,
    "business.compare": BusinessCompare,
    "business.configure": BusinessConfigure,
    "console.close": ConsoleClose,
    "console.allow_changes": ConsoleAllowChanges,
    "tunnel.key": TunnelKey,
    "tunnel.connect": TunnelConnect,
    "tunnel.disconnect": TunnelDisconnect,
    "query.tunnel": QueryTunnel,
}
