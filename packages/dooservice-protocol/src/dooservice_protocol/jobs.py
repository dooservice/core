"""Job kind catalog and per-job argument structs."""

from __future__ import annotations

from enum import StrEnum
import uuid

import msgspec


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
    REPO_PROBE           = "repo.probe"
    ENV_UPDATE_WORKERS   = "env.update_workers"
    ENV_UPDATE_BACKUP_POLICY = "env.update_backup_policy"
    ENV_REBUILD          = "env.rebuild"
    ENV_ROLLBACK         = "env.rollback"
    QUERY_DEPLOYMENTS    = "query.deployments"
    QUERY_DB_HEALTH      = "query.db_health"


    CASE_TURN            = "case.turn"
    SCRIPT_DRAFT         = "script.draft"
    CONFIG_SNAPSHOT      = "config.snapshot"
    CONFIG_DIFF          = "config.diff"
    CONFIG_SWEEP         = "config.sweep"
    PASS_REHEARSE        = "pass.rehearse"  # noqa: S105
    PASS_APPLY           = "pass.apply"  # noqa: S105
    TESTS_RUN            = "tests.run"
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
    # Asked of a server that is being exposed, and of the relay that carries it.
    # The first four go to the server, the last four to the relay.
    TUNNEL_KEY           = "tunnel.key"
    TUNNEL_CONNECT       = "tunnel.connect"
    TUNNEL_DISCONNECT    = "tunnel.disconnect"
    RELAY_IDENTITY       = "relay.identity"
    TUNNEL_CONFIGURE     = "tunnel.configure"
    TUNNEL_FORGET        = "tunnel.forget"
    TUNNEL_STATUS        = "tunnel.status"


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


class ConfigSnapshotArgs(msgspec.Struct):
    """Photograph one environment's configuration and keep it on its own server.

    What comes back is what the orchestrator may hold: how big the photograph is, what it
    could not look at and a digest that says whether anything moved. The rows themselves
    stay where the data is.
    """

    environment_id: str
    purpose:        str = ""


class SnapshotRef(msgspec.Struct):
    """One photograph, named by where it was taken and which one it is."""

    environment_id: str
    snapshot_id:    str


class ConfigDiffArgs(msgspec.Struct):
    """Two photographs, which need not be of the same environment.

    Comparing a space's environment with production is the same operation as comparing
    an environment with itself an hour ago, and it is the one a consultant asks for
    first: what is different between where I am working and what the customer is running.
    """

    before: SnapshotRef
    after:  SnapshotRef


class ConfigSweepArgs(msgspec.Struct):
    """Ask a database what changed since a moment, model by model.

    The photograph only looks at the catalogue. This looks at everything, so a session
    that touched something the catalogue cannot repeat says so instead of producing a
    pass that quietly leaves it out.
    """

    environment_id: str
    since:          str


class PassRehearseArgs(msgspec.Struct):
    """Apply a pass to an environment and then prove it did what it was meant to.

    The environment is the one to rehearse on — a clone of the day, made and thrown away
    by whoever asked — and the script runs afterwards in a transaction that is rolled
    back, so the rehearsal leaves the clone exactly as the pass left it.
    """

    environment_id: str
    operations:     list[dict] = msgspec.field(default_factory=list)
    script:         dict = msgspec.field(default_factory=dict)


class PassApplyArgs(msgspec.Struct):
    """Carry a signed pass into an environment that matters.

    `rehearsal` is what the same operations did on the clone, and it is sent so the agent
    can compare rather than be told the comparison already happened. `force` is the only
    way past a record that moved since the capture, and it exists because the person who
    signs is sometimes the person who made that change themselves.
    """

    environment_id: str
    operations:     list[dict] = msgspec.field(default_factory=list)
    script:         dict = msgspec.field(default_factory=dict)
    rehearsal:      dict = msgspec.field(default_factory=dict)
    backup:         bool = True
    force:          bool = False


class TestsRunArgs(msgspec.Struct):
    """Run a test script against an environment, inside a transaction that is rolled back.

    `production` is not a place, it is a promise: the same script runs the same way in
    both, and neither is left with a record it did not have before.
    """

    environment_id: str
    script:         dict = msgspec.field(default_factory=dict)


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


class RepoProbeArgs(msgspec.Struct):
    """Ask a server whether it can read these repositories, and with what.

    `sealed_token` is an account's credential, sealed for this agent alone and sent for
    this one question: the answer to "can we read Enterprise" is only worth having if it
    is asked with the credential that would actually be used.
    """

    urls:         list[str]
    project_name: str = ""
    sealed_token: str = ""


class ExtraAddonArgs(msgspec.Struct):
    """A repository the platform checks out beside the project's code, not a submodule."""

    url:    str
    branch: str = ""
    slug:   str = ""


class SubmoduleSyncArgs(msgspec.Struct):
    environment_id: str
    #: The account credential for the repositories no key of this project opens —
    #: Enterprise, and anything the consultancy is only a collaborator on. Sealed for this
    #: agent, opened in memory, never written down.
    sealed_token:   str = ""
    #: The repositories this project added through the platform.
    extra:          list[ExtraAddonArgs] = msgspec.field(default_factory=list)
    #: One repository instead of all of them. Bringing in what somebody just added has no
    #: business re-fetching everything else, and neither has the button on its own row.
    only_url:       str = ""
    #: Whether to fetch the project's own repository first. Only what a submodule needs:
    #: it is declared in a commit, and until that commit is here its `.gitmodules` does
    #: not mention it.
    fetch_repository: bool = False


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


class TunnelConnectArgs(msgspec.Struct):
    """Told to a private server: which relay to dial, and as what.

    The server made its own key pair and never sent the private half; what
    comes back down is the relay's public key, where to reach it, and the
    address this server answers on inside the tunnel. Nothing secret travels
    in either direction — a WireGuard peering is two public keys and an
    endpoint.
    """

    relay_public_key: str
    endpoint:         str
    tunnel_ip:        str


class TunnelConfigureArgs(msgspec.Struct):
    """Told to a relay: one server, and the names it answers for.

    Sent again in full whenever the names change, and again when a relay is
    being repaired, so applying it twice has to leave the same machine.
    """

    public_key: str
    tunnel_ip:  str
    hostnames:  list[str] = msgspec.field(default_factory=list)


class TunnelForgetArgs(msgspec.Struct):
    """Told to a relay when a server stops being carried through it."""

    public_key: str
