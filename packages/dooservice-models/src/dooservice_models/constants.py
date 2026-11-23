"""Centralized constants — names, ports, paths, timeouts shared across packages."""

from __future__ import annotations

from pathlib import Path

DEFAULT_DATA_DIR = Path("/var/lib/dooservice")

MODELS_MODULE = "dooservice_db_agent.models"

CLOUDFLARE_API = "https://api.cloudflare.com/client/v4"
HTTP_TIMEOUT_SECS = 30

DOOSERVICE_NETWORK_NAME = "dooservice-shared-network"
#: Each environment's own network, with only its Odoo, the pooler and the proxy on it. The name
#: sorts after the shared network on purpose: Docker takes a container's default route from the
#: first of its networks by name, and the proxy and the pooler must keep the shared one.
TENANT_NETWORK_PREFIX = "dooservice-tenant-"
TENANT_NETWORK_LABEL = "sh.dooservice.tenant-network"
#: Where those networks are carved from: the first range that touches nothing on the machine.
TENANT_NETWORK_POOLS = ("10.213.0.0/16", "10.214.0.0/16", "10.215.0.0/16", "10.216.0.0/16", "10.217.0.0/16")
#: Sixteen addresses each: Odoo, the pooler, the proxy and the one-shot containers of a job.
TENANT_SUBNET_PREFIX = 28
#: What stands between the proxy and Docker: it answers only the reads routing needs, on a
#: network of its own that no instance is on.
DOCKER_API_CONTAINER_NAME = "dooservice-docker-api"
DOCKER_API_NETWORK_NAME = "dooservice-docker-api-network"
DOCKER_API_IMAGE = "tecnativa/docker-socket-proxy:v0.4.2"
DOCKER_API_PORT = 2375

POSTGRES_IMAGE = "ghcr.io/dooservice/dooservice-postgres:16"
POSTGRES_CONTAINER_NAME = "dooservice-postgres-backend"
POSTGRES_VOLUME_NAME = "dooservice-postgres-backend-data"
POSTGRES_DATA_DIR = "/var/lib/postgresql/data"
POSTGRES_PORT = 5432
POSTGRES_SUPERUSER = "dooservice_admin"

PGDOG_IMAGE = "ghcr.io/pgdogdev/pgdog:v0.1.34"
PGDOG_CONTAINER_NAME = "dooservice-pgdog"
PGDOG_CONFIG_DIR = "/etc/pgdog"
PGDOG_PORT = 6432
PGDOG_DEFAULT_POOL_SIZE = 10  # per (user, tenant_db): up to 10 workers per Odoo instance

TRAEFIK_IMAGE = "traefik:v3.7.14"
# What servers ran before Traefik was pinned, removed once nothing uses it.
TRAEFIK_UNPINNED = "traefik:latest"
TRAEFIK_CONTAINER_NAME = "dooservice-traefik"
TRAEFIK_HTTP_PORT = 80
TRAEFIK_HTTPS_PORT = 443

# The snapshot service the servers used to carry. It is no longer installed; the name
# stays so it can be removed from the machines that still have it.
CAPTURE_CONTAINER_NAME = "dooservice-capture"

# The page a browser sees while an Odoo of this server cannot answer it.
STATUS_IMAGE = "ghcr.io/dooservice/dooservice-status:latest"
STATUS_CONTAINER_NAME = "dooservice-status"
STATUS_PORT = 8080
STATUS_DIR_NAME = "status"
# A shared container whose settings changed carries another value here, and is replaced
# by the platform as if its image had changed.
SPEC_LABEL = "dooservice.spec"

ODOO_IMAGE = "ghcr.io/dooservice/dooservice-odoo"
ODOO_DATA_DIR = "/var/lib/odoo"
ODOO_BACKUPS_DIR = "/mnt/backups"
# `/mnt/addons` is the customer's own repository, with its submodules laid out the way
# their repository lays them out.
#
# Mounted read only wherever the environment's own code runs: the agent runs git on that
# tree, and a `.git/config` written from inside a container would have git run whatever it
# names on the host.
ODOO_ADDONS_DIR = "/mnt/addons"
ODOO_ADDONS_MOUNT = f"{ODOO_ADDONS_DIR}:ro"
ODOO_GEVENT_PORT = 8072

#: A development environment: Odoo threaded, in one process, with no limits of its own.
ODOO_DEVELOPMENT_MB = 1280
#: The memory each Odoo process (every worker and the cron) is given room for in its
#: container: what it keeps between requests, and the most one request may add.
ODOO_PROCESS_SOFT_MB = 640
ODOO_PROCESS_HARD_MB = 1280
#: Odoo's `limit_memory_soft` and `limit_memory_hard`, its own defaults. They are measured
#: against a process's virtual memory, far above what it holds: an Odoo of some 250 modules
#: is near 1 GB virtual just started, so lower values recycle every worker as it is born.
ODOO_VIRTUAL_SOFT_MB = 2048
ODOO_VIRTUAL_HARD_MB = 2560
#: The master and the websocket process.
ODOO_SHARED_MB = 512
#: Each worker's ceiling of CPU, in cores: one instance cannot take the whole server.
ODOO_CPUS_PER_WORKER = 2.0
#: Processes and threads one Odoo may hold, so a runaway module cannot exhaust the server's.
#: Far above what its workers, their threads and a report's browser use.
ODOO_PIDS_LIMIT = 2048
#: Every container's log, rotated: a talkative instance does not fill the disk.
CONTAINER_LOG_OPTIONS = {"max-size": "50m", "max-file": "3"}
#
# CPU shares — relative weight, not a hard cap (workers x SHARES_PER_WORKER).
# Default Docker value = 1024. Higher = more priority under contention.
#   workers=1 → 512, workers=2 → 1024, workers=4 → 2048, workers=8 → 4096
ODOO_CPU_SHARES_PER_WORKER = 512

LABEL_MANAGED = "dooservice.managed"
LABEL_PROJECT_ID = "dooservice.project_id"
LABEL_ENVIRONMENT_ID = "dooservice.environment_id"
LABEL_TYPE = "dooservice.type"

CONTAINER_STOP_TIMEOUT_SECONDS = 10
SSL_READINESS_TIMEOUT_SECONDS = 120
SSL_READINESS_POLL_INTERVAL_SECONDS = 5

DOWNLOAD_CHUNK_SIZE = 50 * 1024 * 1024  # 50 MB per download chunk

# Fixed, not configurable. What a customer asks for when something broke is "before
# the weekend" or "before the month closed", and these three windows answer that
# without anybody choosing numbers they have no way to judge.
DAILY_BACKUPS_KEPT = 7
WEEKLY_BACKUPS_KEPT = 4
MONTHLY_BACKUPS_KEPT = 3
# The most pre-deploy backups kept at once. How long each one lives is a time, not a
# count, and is decided by the retention policy.
PRE_DEPLOY_BACKUPS_KEPT = 3
# Somebody took these by hand for a reason, and the reason expires.
MANUAL_BACKUPS_KEPT = 3

CONSOLE_READ_CHUNK_BYTES = 32 * 1024
CONSOLE_UNACKED_WINDOW_BYTES = 256 * 1024
CONSOLE_REPLAY_BYTES = 256 * 1024
CONSOLE_OFFSET_HEADER_BYTES = 8
CONSOLE_PING_TIMEOUT_SECONDS = 60
CONSOLE_IDLE_TIMEOUT_SECONDS = 30 * 60
CONSOLE_MAX_SECONDS = 4 * 60 * 60
CONSOLE_PRODUCTION_IDLE_TIMEOUT_SECONDS = 10 * 60
CONSOLE_PRODUCTION_MAX_SECONDS = 30 * 60
CONSOLE_WATCHDOG_INTERVAL_SECONDS = 5
CONSOLE_MAX_SESSIONS = 8
CONSOLE_TERMINAL_ENVIRONMENT = {"TERM": "xterm-256color", "COLORTERM": "truecolor", "LANG": "C.UTF-8"}

OPERATOR_IMAGE = "ghcr.io/dooservice/dooservice-operator"
OPERATOR_UID = 1500
OPERATOR_GID = 1500
OPERATOR_USER = f"{OPERATOR_UID}:{OPERATOR_GID}"
OPERATOR_HOME = "/home/dooservice"
OPERATOR_HISTORY = f"{OPERATOR_HOME}/.dooservice-history"
OPERATOR_CONTROL_DIR = "/run/dooservice"
OPERATOR_CONTROL_SOCKET = "control.sock"
OPERATOR_MEMORY_LIMIT = "1536m"
OPERATOR_NANO_CPUS = 1_000_000_000
OPERATOR_PIDS_LIMIT = 256
OPERATOR_TMPFS = {
    # `exec`, where Docker would mount it `noexec`: opencode unpacks a native library here
    # and loads it. Nothing gains privileges by it — no setuid, no capabilities.
    "/tmp": "size=256m,exec,nosuid,nodev,mode=1777",
    "/home/dooservice": "size=512m,nosuid,nodev,uid=1500,gid=1500,mode=0700",
}
# Where the environment has no repository. The Odoo image declares the addons directory a
# volume, which Docker would otherwise hand the operator writable — and Odoo loads modules
# from it. Empty and read only, nothing can be put there to install.
OPERATOR_NO_ADDONS_TMPFS = "ro,size=1m,mode=0555"
OPERATOR_LOGS_DEFAULT_LINES = 200

# What a server does on its way to the published platform. A pinned image an environment
# has not taken yet is applied in the window once this many days have passed without a
# deploy taking it; a piece that does not answer by its timeout is put back.
PLATFORM_DIR_NAME = "platform"
PLATFORM_CHECK_SECONDS = 60 * 60
PLATFORM_MIN_FREE_DISK_GB = 5
ENVIRONMENT_IMAGE_GRACE_DAYS = 14
INFRASTRUCTURE_HEALTH_TIMEOUT_SECONDS = 120
ENVIRONMENT_HEALTH_TIMEOUT_SECONDS = 300
HEALTH_POLL_SECONDS = 3
POSTGRES_STOP_TIMEOUT_SECONDS = 60
PREVIOUS_CONTAINER_SUFFIX = "-previous"
INFRASTRUCTURE_ORDER = ("status", "pgdog", "docker-api", "traefik", "postgres")

CASE_READ_ONLY_ROLE_PREFIX = "ro_"

BRIDGE_DIR = "/opt/dooservice-bridge"
BRIDGE_PAYLOAD = f"{BRIDGE_DIR}/payload.py"
BRIDGE_CONTAINER_PREFIX = "dooservice-bridge-"
BRIDGE_LABEL_SESSION = "dooservice.bridge"
BRIDGE_DATA_DIR = "/var/lib/odoo"
BRIDGE_BOOT_TIMEOUT_SECONDS = 240
BRIDGE_CALL_TIMEOUT_SECONDS = 120
BRIDGE_SESSION_MAX_SECONDS = 60 * 60
BRIDGE_READ_CHUNK_BYTES = 64 * 1024
BRIDGE_FRAME_HEADER_BYTES = 8
BRIDGE_MAX_ROWS = 200
BRIDGE_MAX_GROUPS = 100
BRIDGE_STATEMENT_TIMEOUT = "30s"
BRIDGE_MEMORY_LIMIT = "1024m"
BRIDGE_NANO_CPUS = 1_000_000_000
BRIDGE_PIDS_LIMIT = 128
BRIDGE_TMPFS = {
    "/tmp": "size=128m,nosuid,nodev,mode=1777",
    BRIDGE_DATA_DIR: "size=64m,nosuid,nodev,mode=0700",
}
BRIDGE_ENVIRONMENT = {"PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1", "HOME": "/tmp", "LANG": "C.UTF-8"}
BRIDGE_SECRET_FIELD_HINTS = ("password", "passwd", "secret", "token", "api_key", "apikey", "private_key")
BRIDGE_WITHHELD_MODELS = ("res.users.apikeys", "res.users.apikeys.description", "auth_totp.device", "ir.logging")
BRIDGE_WITHHELD_FIELDS = {
    "res.users": ("password", "password_crypt", "totp_secret", "signature"),
    "ir.mail_server": ("smtp_pass",),
    "fetchmail.server": ("password",),
    "iap.account": ("account_token",),
}
BRIDGE_CALLABLE_METHODS = (
    "action_confirm",
    "action_post",
    "action_cancel",
    "action_draft",
    "action_quotation_send",
    "button_validate",
    "button_confirm",
    "button_draft",
    "button_cancel",
)
