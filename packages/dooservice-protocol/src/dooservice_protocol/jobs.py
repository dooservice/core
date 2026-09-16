"""Job kind catalog and per-job argument structs."""

from __future__ import annotations

from enum import StrEnum
import uuid

import msgspec

from .ai import AiAgent, AiProvider, MaskRule, ModelPrice


class JobKind(StrEnum):
    ENV_PROVISION       = "env.provision"
    ENV_START           = "env.start"
    ENV_STOP            = "env.stop"
    ENV_DELETE          = "env.delete"
    ENV_CLONE           = "env.clone"
    BACKUP_CREATE       = "backup.create"
    BACKUP_RESTORE      = "backup.restore"
    PROJECT_CREATE      = "project.create"
    PROJECT_DELETE      = "project.delete"
    QUERY_PROJECTS      = "query.projects"
    QUERY_ENVIRONMENTS  = "query.environments"
    QUERY_BACKUPS       = "query.backups"
    QUERY_BACKUP_DOWNLOAD_URL  = "query.backup.download_url"
    QUERY_BACKUP_MULTIPART_URL = "query.backup.multipart_url"
    BACKUP_MULTIPART_COMPLETE  = "backup.multipart.complete"
    PROJECT_KEY_SETUP    = "project_key.setup"
    SUBMODULE_KEY_SETUP  = "submodule_key.setup"
    SUBMODULE_KEY_DELETE = "submodule_key.delete"
    SUBMODULE_SYNC       = "submodule.sync"
    ENV_UPDATE_WORKERS   = "env.update_workers"
    ENV_UPDATE_BACKUP_POLICY = "env.update_backup_policy"
    ENV_REBUILD          = "env.rebuild"
    ENV_ROLLBACK         = "env.rollback"
    QUERY_DEPLOYMENTS    = "query.deployments"
    QUERY_DB_HEALTH      = "query.db_health"


    ENV_LOGS             = "env.logs"
    DOMAIN_SET           = "domain.set"
    DOMAIN_REMOVE        = "domain.remove"
    DOMAIN_VERIFY        = "domain.verify"
    GIT_PULL             = "git.pull"
    NATS_CREDENTIALS_SET = "nats_credentials.set"
    PROXY_CONFIGURE      = "proxy.configure"
    PROXY_CERTIFICATE_REQUEST = "proxy.certificate_request"
    PROXY_CERTIFICATE         = "proxy.certificate"
    BACKUP_RETENTION     = "backup.retention"
    CONSOLE_OPEN         = "console.open"
    CONSOLE_CLOSE        = "console.close"
    AI_CASE_TURN         = "ai.case.turn"
    AI_CASE_STOP         = "ai.case.stop"
    AI_PROFILE_DISCOVER  = "ai.profile.discover"
    AI_CHANGESET_REHEARSE = "ai.changeset.rehearse"
    AI_CHANGESET_APPLY    = "ai.changeset.apply"


# ── Per-kind argument structs ─────────────────────────────────────────────────


class EnvProvisionArgs(msgspec.Struct):
    project_name:   str
    mode:           str              = "development"
    #: The full hostname this environment answers on, decided by the orchestrator.
    #: It owns the platform domain, and it has already created the DNS record —
    #: deriving it a second time here is how the two sides drift apart.
    primary_domain: str              = ""
    environment_id: uuid.UUID | None = None
    odoo_version:   str | None       = None
    admin_email:    str              = ""
    admin_password: str              = ""
    timezone:       str | None       = None
    language:       str | None       = None
    repo_full_name: str | None       = None
    branch:         str | None       = None
    has_repository: bool             = False
    neutralize:     bool             = True
    auto_backup_enabled: bool        = True
    base_workers:   int              = 1


class EnvStartArgs(msgspec.Struct):
    environment_id: str


class EnvStopArgs(msgspec.Struct):
    environment_id: str


class EnvDeleteArgs(msgspec.Struct):
    environment_id: str


class EnvCloneArgs(msgspec.Struct):
    """Copy an environment's data into a new one.

    `base_workers` is the new environment's, decided by whoever checked that it fits:
    a clone of a four-worker production is a development environment, not a second
    production-sized one.
    """

    source_environment_id: str
    mode:                  str              = "development"
    primary_domain:        str              = ""
    environment_id:        uuid.UUID | None = None
    branch:                str | None       = None
    neutralize:            bool             = True
    base_workers:          int              = 0


class BackupCreateArgs(msgspec.Struct):
    environment_id: str
    backup_type: str = "full"  # full | database
    description: str = ""


class BackupRestoreArgs(msgspec.Struct):
    environment_id: str
    backup_id: str


class BackupDownloadUrlArgs(msgspec.Struct):
    backup_id:  str
    expires_in: int = 3600


class MultipartPart(msgspec.Struct):
    PartNumber: int
    ETag:       str


class BackupMultipartUrlArgs(msgspec.Struct):
    environment_id: str
    file_size:      int
    expires_in:     int = 3600


class BackupMultipartCompleteArgs(msgspec.Struct):
    """Recording a backup a browser uploaded, after the orchestrator closed it.

    `upload_id` and `parts` are what the browser reported and the orchestrator already
    used to complete the upload; they travel on so the agent's row says what happened.

    `backup_id` is decided by the orchestrator rather than the agent, because the
    orchestrator has to file the copy against an id before the agent has written a
    row. Empty means an older orchestrator sent this and the agent names it itself.
    """

    environment_id: str
    object_key:     str
    upload_id:      str
    parts:          list[MultipartPart]
    file_size:      int
    description:    str = ""
    backup_id:      str = ""


class ProjectCreateArgs(msgspec.Struct):
    name:           str
    has_repository: bool       = False
    repo_full_name: str | None = None
    odoo_version:   str        = "19.0"
    timezone:       str        = "UTC"
    language:       str        = "en_US"


class ProjectDeleteArgs(msgspec.Struct):
    name: str


class QueryEnvironmentsArgs(msgspec.Struct):
    project_name: str


class QueryDatabaseHealthArgs(msgspec.Struct):
    """Which environment's database to look at.

    The environment rather than the database name: what a database is called is the
    agent's business, and the orchestrator has never had to know it.
    """

    environment_id: str


class QueryBackupsArgs(msgspec.Struct):
    environment_id: str


class DomainSetArgs(msgspec.Struct):
    environment_id: str
    domain: str


class DomainRemoveArgs(msgspec.Struct):
    environment_id: str


class DomainVerifyArgs(msgspec.Struct):
    environment_id: str


class EnvLogsArgs(msgspec.Struct):
    environment_id: str
    tail: int = 200


class NatsCredentialsSetArgs(msgspec.Struct):
    """A NATS identity handed to an agent over the bus it is already trusted on.

    Sent as a request-reply so the orchestrator learns whether the agent actually
    stored it — the whole cutover depends on knowing every agent holds one.
    """

    creds: str
    expires_at: int


class BackupRetentionArgs(msgspec.Struct):
    """Run the retention policy over one environment.

    `dry_run` is what makes this safe to point at a fleet that has been keeping every
    backup it ever took: it answers with what it would let go, and touches nothing.
    """

    environment_id: str
    dry_run:        bool = True


class ProxyConfigureArgs(msgspec.Struct):
    """How this server's proxy answers: the domain it serves and how it gets certs.

    Every field here is public by construction. The DNS credentials that used to sit
    beside them stayed behind on the orchestrator, which is the only party that
    creates records now — so there is nothing in this payload that would matter if it
    were read off the wire, and nothing to rotate on a server if it were.

    Adding a credential field here would undo that quietly, which is why the
    contract test asserts the configured token appears in no encoded payload.
    """

    base_domain:       str
    secondary_domains: list[str] = msgspec.field(default_factory=list)
    acme_email:        str       = ""
    staging:           bool      = False
    dashboard_enabled: bool      = False
    dashboard_domain:  str       = ""
    server_ip:         str       = ""
    tls_mode:          str       = "acme_http"


TLS_MODES = ("acme_http", "supplied", "none")


class ProxyCertificateRequestArgs(msgspec.Struct):
    """Ask a server for a signing request for the names it serves.

    The private key is made on that server and never leaves it, so a certificate can
    be issued for a machine nobody can reach from the internet without any secret
    travelling: what comes back is a CSR, and what goes down is the signed
    certificate. Both are public documents.
    """

    domains: list[str]


class ProxyCertificateArgs(msgspec.Struct):
    """The certificate a server is to serve, signed against the CSR it produced."""

    domains:     list[str]
    certificate: str
    expires_at:  str = ""



class ProjectKeySetupArgs(msgspec.Struct):
    project_name: str


class SubmoduleKeySetupArgs(msgspec.Struct):
    project_name: str
    repo_url:     str


class SubmoduleKeyDeleteArgs(msgspec.Struct):
    project_name: str
    repo_url:     str


class SubmoduleSyncArgs(msgspec.Struct):
    environment_id: str


class GitPullArgs(msgspec.Struct):
    environment_id: str
    branch:         str | None = None
    commit:         str | None = None


class WorkersUpdateArgs(msgspec.Struct):
    environment_id: str
    workers:        int


class BackupPolicyUpdateArgs(msgspec.Struct):
    environment_id:      str
    auto_backup_enabled: bool


class EnvRebuildArgs(msgspec.Struct):
    environment_id: str


class EnvRollbackArgs(msgspec.Struct):
    environment_id: str
    revision:       int


class QueryDeploymentsArgs(msgspec.Struct):
    environment_id: str


class ConsoleTool(StrEnum):
    """What a console session runs: a shell, Claude Code or opencode.

    All three run in an operator — a separate container started for the session, next
    to the environment, with its code and database and none of its privileges. Nothing
    runs inside the environment's own container, which is serving its users.
    """

    SHELL    = "shell"
    CLAUDE   = "claude"
    OPENCODE = "opencode"

    @property
    def is_ai(self) -> bool:
        return self in (ConsoleTool.CLAUDE, ConsoleTool.OPENCODE)


class ConsoleOpenArgs(msgspec.Struct):
    """Start an interactive terminal on one environment.

    Sent as a request-reply, and answered as soon as the session is accepted rather than
    when it is ready: starting a process can take longer than the orchestrator waits for
    a reply, and every other query to this agent would wait behind it. Readiness is
    announced on the session's own `evt` subject.

    `cols` and `rows` are the browser's terminal at the moment it asked, so the first
    screen is drawn at the right size instead of being redrawn a moment later.

    `language` is the one the person has the dashboard in, such as `es` or `en`: the AI
    tools answer in it for the whole session, whatever language the files and logs they
    read are in. Empty when unknown.
    """

    session_id:     str
    environment_id: str
    tool:           ConsoleTool = ConsoleTool.SHELL
    cols:           int = 80
    rows:           int = 24
    language:       str = ""


class ConsoleCloseArgs(msgspec.Struct):
    session_id: str
    reason:     str = "closed"


class AiCaseTurnArgs(msgspec.Struct):
    """Ask one question in an AI case, starting the case if it is new.

    Sent as a request-reply and never through JetStream: it carries the organisation's
    API key, which must not be written to a stream. Answered once the turn is accepted;
    the answer itself arrives as events on the case's `evt` subject.

    The provider, key, model, prices, masking rules and remaining budget travel with every
    turn because the runner does not outlive an idle case: whatever it needs is handed to
    it again. The budget is money, in millionths of a dollar, and the runner prices what it
    spends with `price` — providers do not weigh input and output alike, so a count of
    tokens would mean something different for each.
    """

    case_id:          str
    environment_id:   str
    text:             str
    provider:         AiProvider
    api_key:          str
    model:            str
    price:            ModelPrice
    budget_microusd:  int
    masking:          list[MaskRule] = []
    language:         str = ""
    agent:            AiAgent = AiAgent.IMPLEMENTER
    profile:          str = ""


class AiProfileDiscoverArgs(msgspec.Struct):
    """Read how one environment's Odoo is set up: the company profile every agent starts from.

    Configuration only — localization, modules, chart of accounts, taxes, journals,
    warehouses, price lists, user groups, automations and data volumes — read with the
    environment's read-only database user. No model is called and no key is needed, so it
    runs at night on its own. Answered with the profile when it is read.
    """

    environment_id: str


class ChangeStepArgs(msgspec.Struct):
    """One configuration change, in the vocabulary the plan already speaks.

    The same struct travels for a rehearsal and for the real thing: what differs is the
    environment it is carried out on, never the step, because a step that had to be
    rewritten to reach production would no longer be the one that was approved.
    """

    area:      str
    operation: str
    target:    str
    value:     str = ""
    location:  str = ""
    reason:    str = ""
    risk:      str = "low"
    payload:   dict = {}


class AiChangeSetRehearseArgs(msgspec.Struct):
    """Carry a change set out on an environment that can be thrown away.

    Answered with what each step did — the state before and after — which is what the
    person reviews. Sent as a request-reply with a long timeout: installing modules is
    minutes of work, and nothing about it belongs in a stream.
    """

    change_set_id:  str
    environment_id: str
    steps:          list[ChangeStepArgs] = []
    checks:         list[str] = []


class AiChangeSetApplyArgs(msgspec.Struct):
    """Carry an approved change set out on production.

    The only path that writes to a customer's live database, and it is answered for:
    back up first, verify that production still looks like the rehearsal found it, repeat
    the same steps, and check the result. `rehearsal` travels so the agent can make that
    comparison without asking this side for it again.
    """

    change_set_id:  str
    environment_id: str
    steps:          list[ChangeStepArgs] = []
    checks:         list[str] = []
    rehearsal:      dict = {}


class AiCaseStopArgs(msgspec.Struct):
    case_id: str
    reason:  str = "stopped"
