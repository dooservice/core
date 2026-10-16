"""Job kind catalog and per-job argument structs."""

from __future__ import annotations

from enum import StrEnum
import uuid

import msgspec


class JobKind(StrEnum):
    ENV_PROVISION = "env.provision"
    ENV_START = "env.start"
    ENV_STOP = "env.stop"
    ENV_DELETE = "env.delete"
    ENV_CLONE = "env.clone"
    BACKUP_CREATE = "backup.create"
    BACKUP_RESTORE = "backup.restore"
    PROJECT_CREATE = "project.create"
    PROJECT_DELETE = "project.delete"
    QUERY_PROJECTS = "query.projects"
    QUERY_ENVIRONMENTS = "query.environments"

    #: A configuration session: read the environment, plan what usually makes sense here,
    #: and turn one request into actions. None of the three writes anything.
    QUERY_BACKUPS = "query.backups"
    QUERY_BACKUP_DOWNLOAD_URL = "query.backup.download_url"
    QUERY_BACKUP_MULTIPART_URL = "query.backup.multipart_url"
    BACKUP_MULTIPART_COMPLETE = "backup.multipart.complete"
    PROJECT_KEY_SETUP = "project_key.setup"
    SUBMODULE_KEY_SETUP = "submodule_key.setup"
    SUBMODULE_KEY_DELETE = "submodule_key.delete"
    SUBMODULE_SYNC = "submodule.sync"
    CODE_PUBLISH = "code.publish"
    #: The branches of one repository, read from this server with the key that opens it.
    REPO_BRANCHES = "repo.branches"
    #: Frees the disk gitd's copies of repositories no environment uses take.
    GITD_FREE_SPACE = "gitd.free_space"
    #: Takes away what no environment of this server owns any more: see `CollectorWanted`.
    COLLECTOR_RUN = "collector.run"
    ENV_UPDATE_WORKERS = "env.update_workers"
    ENV_UPDATE_BACKUP_POLICY = "env.update_backup_policy"
    ENV_REBUILD = "env.rebuild"
    ENV_ROLLBACK = "env.rollback"
    QUERY_DEPLOYMENTS = "query.deployments"
    QUERY_DB_HEALTH = "query.db_health"
    ENV_LOGS = "env.logs"
    DOMAIN_SET = "domain.set"
    DOMAIN_REMOVE = "domain.remove"
    DOMAIN_VERIFY = "domain.verify"
    GIT_PULL = "git.pull"
    NATS_CREDENTIALS_SET = "nats_credentials.set"
    PROXY_CONFIGURE = "proxy.configure"
    PROXY_CERTIFICATE_REQUEST = "proxy.certificate_request"
    PROXY_CERTIFICATE = "proxy.certificate"
    BACKUP_RETENTION = "backup.retention"
    BACKUP_VERIFY = "backup.verify"
    CONSOLE_OPEN = "console.open"
    CONSOLE_CLOSE = "console.close"
    CONSOLE_ALLOW_CHANGES = "console.allow_changes"
    # Asked of a server that is being exposed, and of the relay that carries it.
    # The first four go to the server, the last four to the relay.
    TUNNEL_KEY = "tunnel.key"
    TUNNEL_CONNECT = "tunnel.connect"
    TUNNEL_DISCONNECT = "tunnel.disconnect"
    RELAY_IDENTITY = "relay.identity"
    TUNNEL_CONFIGURE = "tunnel.configure"
    TUNNEL_FORGET = "tunnel.forget"
    TUNNEL_STATUS = "tunnel.status"
    #: Asks the server's updater to install the current release now. The agent only
    #: passes it on: the updater runs as its own root service and survives the
    #: agent's restart.
    AGENT_UPDATE = "agent.update"
    #: The shared containers onto what the platform pins, now rather than in the window.
    PLATFORM_APPLY_SHARED = "platform.apply_shared"
    #: What the server's owner decided about its updates: for now, whether it gets new
    #: platforms before everybody else. Kept beside the update request, for the updater.
    AGENT_SETTINGS = "agent.settings"
    #: Recreates an environment's container on the Odoo image the platform pins now, with
    #: a backup first and the old image back if it does not come up.
    ENV_RENEW_IMAGE = "env.renew_image"
    #: The business layer of a project, on its server: production read without AI; the
    #: Cartographer, Reception, Support and Functional agents asked with a sealed account;
    #: cases rehearsed on a test copy and approved changes applied to production.
    BUSINESS_READ = "business.read"
    BUSINESS_PROPOSE = "business.propose"
    BUSINESS_CASES = "business.cases"
    BUSINESS_RUN = "business.run"
    BUSINESS_CLASSIFY = "business.classify"
    BUSINESS_ANSWER = "business.answer"
    BUSINESS_UNDERSTAND = "business.understand"
    BUSINESS_PLAN = "business.plan"
    BUSINESS_APPLY = "business.apply"
    BUSINESS_UNDO = "business.undo"
    BUSINESS_INTERVIEW = "business.interview"
    BUSINESS_TEMPLATE = "business.template"
    BUSINESS_COMPARE = "business.compare"
    #: The assistant's key written into production's odoo.conf.
    BUSINESS_CONFIGURE = "business.configure"


class EnvProvisionArgs(msgspec.Struct):
    project_name: str
    mode: str = "development"
    #: The full hostname this environment answers on, decided by the orchestrator.
    #: It owns the platform domain, and it has already created the DNS record —
    #: deriving it a second time here is how the two sides drift apart.
    primary_domain: str = ""
    environment_id: uuid.UUID | None = None
    odoo_version: str | None = None
    admin_email: str = ""
    admin_password: str = ""
    timezone: str | None = None
    language: str | None = None
    repo_full_name: str | None = None
    branch: str | None = None
    has_repository: bool = False
    neutralize: bool = True
    auto_backup_enabled: bool = True
    base_workers: int = 1
    #: The account's credential, for the repositories in `token_repos`. Sealed for this
    #: agent, opened in memory, never written down.
    sealed_token: str = ""
    #: The private repositories the connected account collaborates on without
    #: administering them: read with its token, because no key of ours can be installed
    #: there. Every other repository is read with a key.
    token_repos: list[str] = msgspec.field(default_factory=list)


class EnvStartArgs(msgspec.Struct):
    environment_id: str


class EnvStopArgs(msgspec.Struct):
    environment_id: str


class EnvDeleteArgs(msgspec.Struct):
    environment_id: str
    #: A temporary copy whose time is up: its addresses say it expired, for a while.
    expired: bool = False


class BackupOrigin(StrEnum):
    """Where a restore takes its file from. None named takes the fastest there is."""

    ANY = ""
    SERVER = "server"
    PRIMARY = "primary"
    VAULT = "vault"


class EnvCloneArgs(msgspec.Struct):
    """Copy an environment's data into a new one.

    `base_workers` is the new environment's, decided by whoever checked that it fits:
    a clone of a four-worker production is a development environment, not a second
    production-sized one.

    `backup_id` clones a full backup of the source instead of the source as it is now,
    its file taken from `origin` the way a restore takes it. An agent says it can with
    `clone/from-backup`; one that cannot ignores the field.
    """

    source_environment_id: str
    mode: str = "development"
    primary_domain: str = ""
    environment_id: uuid.UUID | None = None
    branch: str | None = None
    neutralize: bool = True
    base_workers: int = 0
    sealed_token: str = ""
    backup_id: str = ""
    origin: BackupOrigin = BackupOrigin.ANY
    token_repos: list[str] = msgspec.field(default_factory=list)


class BackupCreateArgs(msgspec.Struct):
    environment_id: str
    backup_type: str = "full"  # full | database
    description: str = ""


class BackupRestoreArgs(msgspec.Struct):
    environment_id: str
    backup_id: str
    origin: BackupOrigin = BackupOrigin.ANY


class MultipartPart(msgspec.Struct):
    PartNumber: int
    ETag: str


class BackupMultipartCompleteArgs(msgspec.Struct):
    """Recording a backup a browser uploaded, after the orchestrator closed it.

    `upload_id` and `parts` are what the browser reported and the orchestrator already
    used to complete the upload; they travel on so the agent's row says what happened.

    `backup_id` is decided by the orchestrator rather than the agent, because the
    orchestrator has to file the copy against an id before the agent has written a
    row. Empty means an older orchestrator sent this and the agent names it itself.
    """

    environment_id: str
    object_key: str
    upload_id: str
    parts: list[MultipartPart]
    file_size: int
    description: str = ""
    backup_id: str = ""


class ProjectCreateArgs(msgspec.Struct):
    name: str
    has_repository: bool = False
    repo_full_name: str | None = None
    odoo_version: str = ""
    timezone: str = "UTC"
    language: str = "en_US"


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

    `forget_history` deletes the records of backups that no longer have a file — retired
    or failed — after the policy has run, so what is left describes what exists.
    """

    environment_id: str
    dry_run: bool = True
    forget_history: bool = False


class BackupVerifyArgs(msgspec.Struct):
    """Restore one backup into a database of its own, count what came back, drop it.

    `backup_id` empty means the newest good backup of the environment that is not a
    pre-deploy one: that is the one somebody would restore after a disaster.
    """

    environment_id: str
    backup_id: str = ""


class ProxyConfigureArgs(msgspec.Struct):
    """How this server's proxy answers: the domain it serves and how it gets certs.

    Every field here is public by construction. The DNS credentials that used to sit
    beside them stayed behind on the orchestrator, which is the only party that
    creates records now — so there is nothing in this payload that would matter if it
    were read off the wire, and nothing to rotate on a server if it were.

    Adding a credential field here would undo that quietly, which is why the
    contract test asserts the configured token appears in no encoded payload.
    """

    base_domain: str
    secondary_domains: list[str] = msgspec.field(default_factory=list)
    acme_email: str = ""
    staging: bool = False
    dashboard_enabled: bool = False
    dashboard_domain: str = ""
    server_ip: str = ""
    tls_mode: str = "acme_http"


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

    domains: list[str]
    certificate: str
    expires_at: str = ""


class ProjectKeySetupArgs(msgspec.Struct):
    project_name: str


class SubmoduleKeySetupArgs(msgspec.Struct):
    project_name: str
    repo_url: str


class SubmoduleKeyDeleteArgs(msgspec.Struct):
    project_name: str
    repo_url: str


class CodePublishArgs(msgspec.Struct):
    """Push what was committed in a development environment and open its pull requests.

    `sealed_token` is the account's credential, the only one that writes: deploy keys are
    read only. `title` and `body` are the pull request's; empty, they are made from the
    commits, in `language`.
    """

    environment_id: str
    sealed_token: str = ""
    title: str = ""
    body: str = ""
    language: str = ""


class SubmoduleSyncArgs(msgspec.Struct):
    environment_id: str
    #: As in `EnvProvisionArgs`: the account's token and the repositories it reads.
    sealed_token: str = ""
    token_repos: list[str] = msgspec.field(default_factory=list)
    #: One repository instead of all of them. Bringing in what somebody just added has no
    #: business re-fetching everything else, and neither has the button on its own row.
    only_url: str = ""
    #: Whether to fetch the project's own repository first. Only what a submodule needs:
    #: it is declared in a commit, and until that commit is here its `.gitmodules` does
    #: not mention it.
    fetch_repository: bool = False


class RepoBranchesArgs(msgspec.Struct):
    """The branches of a repository GitHub's API does not show the connected account.

    Read with what a checkout of this project would read it with: its own key when it has
    one, the project's otherwise, or the token when `token_repos` names it.
    """

    project_name: str
    url: str
    sealed_token: str = ""
    token_repos: list[str] = msgspec.field(default_factory=list)


class GitdFreeSpaceArgs(msgspec.Struct):
    """Remove the copies of repositories no environment uses and nothing has used for
    `unused_days`. gitd refuses anything under a day."""

    unused_days: int = 30


class GitPullArgs(msgspec.Struct):
    environment_id: str
    branch: str | None = None
    commit: str | None = None
    #: As in `EnvProvisionArgs`: the account's token and the repositories it reads.
    sealed_token: str = ""
    token_repos: list[str] = msgspec.field(default_factory=list)


class WorkersUpdateArgs(msgspec.Struct):
    environment_id: str
    workers: int


class BackupPolicyUpdateArgs(msgspec.Struct):
    environment_id: str
    auto_backup_enabled: bool


class EnvRebuildArgs(msgspec.Struct):
    environment_id: str
    sealed_token: str = ""
    token_repos: list[str] = msgspec.field(default_factory=list)


class EnvRollbackArgs(msgspec.Struct):
    environment_id: str
    revision: int
    sealed_token: str = ""
    token_repos: list[str] = msgspec.field(default_factory=list)


class QueryDeploymentsArgs(msgspec.Struct):
    environment_id: str


class ConsoleTool(StrEnum):
    """What a console session runs: a shell, Claude Code or opencode.

    All three run in an operator — a separate container started for the session, next
    to the environment, with its code and database and none of its privileges. Nothing
    runs inside the environment's own container, which is serving its users.
    """

    SHELL = "shell"
    CLAUDE = "claude"
    OPENCODE = "opencode"

    @property
    def is_ai(self) -> bool:
        return self in (ConsoleTool.CLAUDE, ConsoleTool.OPENCODE)


class ConsoleAiMode(StrEnum):
    """What the AI tools of a console are there to do.

    `code` develops in the project's repository and publishes pull requests; `functional`
    configures Odoo through its data and writes no code, with the repository mounted
    read-only and `psql` refusing writes. Without a repository a console is functional
    whatever was asked.
    """

    CODE = "code"
    FUNCTIONAL = "functional"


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

    `author_name` and `author_email` are the person's, and sign every commit made in the
    session: a published branch is pushed with the account that connected the project,
    and GitHub should still say who wrote each change.

    `sealed_token` comes only for somebody who may publish, so `dooservice publish` in the
    console can. It stays sealed in the agent's memory until it is used, and never reaches
    the console's container.

    `user_id` is whose conversations the console carries: theirs and nobody else's.
    `resume` picks up the last one; off, the AI tools start a new one.

    `ai_mode` is what the person chose the AI for; an orchestrator that does not send it
    gets `code`, what a console with a repository always was.

    `production` is the orchestrator saying it means a production environment, which an
    agent opens only when told so, read only, without the repository and for at most half
    an hour; `production_ai` that the organization lets the AI tools in there too.
    """

    session_id: str
    environment_id: str
    tool: ConsoleTool = ConsoleTool.SHELL
    cols: int = 80
    rows: int = 24
    language: str = ""
    author_name: str = ""
    author_email: str = ""
    sealed_token: str = ""
    user_id: str = ""
    resume: bool = True
    ai_mode: ConsoleAiMode = ConsoleAiMode.CODE
    production: bool = False
    production_ai: bool = False


class ConsoleCloseArgs(msgspec.Struct):
    session_id: str
    reason: str = "closed"


class ConsoleAllowChangesArgs(msgspec.Struct):
    """Until when, in seconds since the epoch, a production session may change its database;
    zero takes it back."""

    session_id: str
    until: float = 0


class TunnelConnectArgs(msgspec.Struct):
    """Told to a private server: which relay to dial, and as what.

    The server made its own key pair and never sent the private half; what
    comes back down is the relay's public key, where to reach it, and the
    address this server answers on inside the tunnel. Nothing secret travels
    in either direction — a WireGuard peering is two public keys and an
    endpoint.
    """

    relay_public_key: str
    endpoint: str
    tunnel_ip: str
