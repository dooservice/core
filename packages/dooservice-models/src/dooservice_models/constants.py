"""Centralized constants — names, ports, paths, timeouts shared across packages."""

from __future__ import annotations

from pathlib import Path

# ── Default data dirs ────────────────────────────────────────────────────────
DEFAULT_DATA_DIR = Path("/var/lib/dooservice")
DEFAULT_PG_SUPERUSER_PASSWORD = "dooservice_super_change_me"  # noqa: S105

# ── DB ───────────────────────────────────────────────────────────────────────
MODELS_MODULE = "dooservice_db_agent.models"

# ── External APIs ────────────────────────────────────────────────────────────
CLOUDFLARE_API     = "https://api.cloudflare.com/client/v4"
HTTP_TIMEOUT_SECS  = 30

# ── Docker network ───────────────────────────────────────────────────────────
DOOSERVICE_NETWORK_NAME = "dooservice-shared-network"

# ── Postgres backend ─────────────────────────────────────────────────────────
POSTGRES_IMAGE = "ghcr.io/dooservice/dooservice-postgres:16"
POSTGRES_CONTAINER_NAME = "dooservice-postgres-backend"
POSTGRES_VOLUME_NAME = "dooservice-postgres-backend-data"
POSTGRES_DATA_DIR = "/var/lib/postgresql/data"
POSTGRES_PORT = 5432
POSTGRES_SUPERUSER = "dooservice_admin"

# ── PgDog pooler ─────────────────────────────────────────────────────────────
PGDOG_IMAGE = "ghcr.io/pgdogdev/pgdog:v0.1.34"
PGDOG_CONTAINER_NAME = "dooservice-pgdog"
PGDOG_CONFIG_DIR = "/etc/pgdog"
PGDOG_PORT = 6432
PGDOG_DEFAULT_POOL_SIZE     = 10  # per (user, tenant_db): up to 10 workers per Odoo instance
PGDOG_MAINTENANCE_POOL_SIZE = 3   # per (user, postgres): only used during db init/clone

# ── Traefik proxy ────────────────────────────────────────────────────────────
TRAEFIK_IMAGE = "traefik:latest"
TRAEFIK_CONTAINER_NAME = "dooservice-traefik"
TRAEFIK_HTTP_PORT = 80
TRAEFIK_HTTPS_PORT = 443

# El servicio de capturas que llevaban los servidores. Ya no se instala; el nombre
# se queda para poder quitarlo de las máquinas que aún lo tienen.
CAPTURE_CONTAINER_NAME = "dooservice-capture"

# ── Odoo container ───────────────────────────────────────────────────────────
ODOO_IMAGE = "ghcr.io/dooservice/dooservice-odoo"
ODOO_DATA_DIR = "/var/lib/odoo"
ODOO_BACKUPS_DIR = "/mnt/backups"
# Two directories, because two different people own what is in them. `/mnt/addons` is the
# customer's own repository, with its submodules laid out the way their repository lays
# them out. `/mnt/extra-addons` is what the platform checked out beside it, one folder per
# repository. Keeping them apart is what lets the platform add code without ever writing
# inside somebody else's working copy.
#
# Both are mounted read only wherever the environment's own code runs: the agent runs git
# on those trees, and a `.git/config` written from inside a container would have git run
# whatever it names on the host.
ODOO_ADDONS_DIR = "/mnt/addons"
ODOO_ADDONS_MOUNT = f"{ODOO_ADDONS_DIR}:ro"
ODOO_EXTRA_ADDONS_DIR = "/mnt/extra-addons"
ODOO_EXTRA_ADDONS_MOUNT = f"{ODOO_EXTRA_ADDONS_DIR}:ro"
ODOO_HTTP_PORT = 8069
ODOO_GEVENT_PORT = 8072

# Resource limits per Odoo container.
#
# Memory — ceil to nearest GB: ceil((BASE + workers × PER_WORKER) × SAFETY / 1024)
#   workers=1 → 2 GB, workers=2 → 3 GB, workers=4 → 4 GB, workers=8 → 7 GB
ODOO_WORKER_BASE_MB      = 1024   # master process + gevent + OS overhead
ODOO_WORKER_SIZE_MB      = 512    # memory per HTTP worker process
ODOO_MEMORY_SAFETY       = 1.25   # 25% headroom for memory spikes
#
# CPU shares — relative weight, not a hard cap (workers × SHARES_PER_WORKER).
# Default Docker value = 1024. Higher = more priority under contention.
#   workers=1 → 512, workers=2 → 1024, workers=4 → 2048, workers=8 → 4096
ODOO_CPU_SHARES_PER_WORKER = 512

# ── Docker container labels ──────────────────────────────────────────────────
LABEL_MANAGED = "dooservice.managed"
LABEL_PROJECT_ID = "dooservice.project_id"
LABEL_ENVIRONMENT_ID = "dooservice.environment_id"
LABEL_TYPE = "dooservice.type"

# ── Timeouts (seconds) ───────────────────────────────────────────────────────
ODOO_HEALTH_TIMEOUT_SECONDS = 180
CONTAINER_STOP_TIMEOUT_SECONDS = 10
SSL_READINESS_TIMEOUT_SECONDS = 120
SSL_READINESS_POLL_INTERVAL_SECONDS = 5

# ── Backup storage ───────────────────────────────────────────────────────────
MULTIPART_PART_SIZE  = 50 * 1024 * 1024  # 50 MB per upload part
DOWNLOAD_CHUNK_SIZE  = 50 * 1024 * 1024  # 50 MB per download chunk

# ── How many backups an environment keeps ────────────────────────────────────
# Fixed, not configurable. What a customer asks for when something broke is "before
# the weekend" or "before the month closed", and these three windows answer that
# without anybody choosing numbers they have no way to judge.
DAILY_BACKUPS_KEPT   = 7
WEEKLY_BACKUPS_KEPT  = 4
MONTHLY_BACKUPS_KEPT = 3
# The safety net under a deploy, and nothing older: reverting to a commit from two
# months ago is not a rollback, it is a restore, and that is what the dailies are for.
PRE_DEPLOY_BACKUPS_KEPT = 3
# Somebody took these by hand for a reason, and the reason expires.
MANUAL_BACKUPS_KEPT = 5

CONSOLE_READ_CHUNK_BYTES = 32 * 1024
CONSOLE_UNACKED_WINDOW_BYTES = 256 * 1024
CONSOLE_REPLAY_BYTES = 256 * 1024
CONSOLE_OFFSET_HEADER_BYTES = 8
CONSOLE_PING_TIMEOUT_SECONDS = 60
CONSOLE_IDLE_TIMEOUT_SECONDS = 30 * 60
CONSOLE_MAX_SECONDS = 4 * 60 * 60
CONSOLE_WATCHDOG_INTERVAL_SECONDS = 5
CONSOLE_MAX_SESSIONS = 8
CONSOLE_TERMINAL_ENVIRONMENT = {"TERM": "xterm-256color", "COLORTERM": "truecolor", "LANG": "C.UTF-8"}

OPERATOR_IMAGE = "ghcr.io/dooservice/dooservice-operator"
OPERATOR_UID = 1500
OPERATOR_GID = 1500
OPERATOR_USER = f"{OPERATOR_UID}:{OPERATOR_GID}"
OPERATOR_HOME = "/home/dooservice"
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
OPERATOR_IMAGE_REFRESH_SECONDS = 6 * 60 * 60
OPERATOR_LOGS_DEFAULT_LINES = 200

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

CASE_RUNNER_IMAGE = "ghcr.io/dooservice/dooservice-case-runner:1"
CASE_RUNNER_MEMORY_LIMIT = "768m"
CASE_RUNNER_NANO_CPUS = 1_000_000_000
CASE_RUNNER_PIDS_LIMIT = 64
CASE_RUNNER_TMPFS = {"/tmp": "size=64m,nosuid,nodev,mode=1777"}
CASE_TURN_MAX_SECONDS = 15 * 60
